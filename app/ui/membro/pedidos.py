"""Telas 23, 28 a 31: ajustes e saídas do contrato, e informar problema, no detalhe do registro.

Os pedidos abrem em diálogo; o pedido em andamento aparece num bloco próprio, com a ação de quem responde ou assina.
"""

from datetime import date
from decimal import Decimal

from nicegui import ui

from app.db import sessao
from app.domain.catalogos import MESES
from app.domain.formatos import formatar_inteiro, formatar_reais
from app.domain.models import Pedido, Registro, TipoPessoa, Usuario, Vinculo
from app.services import armazens, membros, ocorrencias, pedidos
from app.services.adesao import Arquivo
from app.services.pedidos import QUEM_PAGA, ROTULO, SITUACAO, DadosPedido
from app.ui.componentes import bloco, notificar_erros
from app.ui.tema import aviso_simulado

COR_SITUACAO = {'aguardando_resposta': 'accent', 'em_assinatura': 'accent', 'assinado': 'primary',
                'recusado': 'grey-6', 'cancelado': 'grey-6'}  # fmt: skip

# Fora da tela por ora (decisão de 15/12/2026). O serviço e o diálogo continuam prontos para voltar
TROCA_DE_COMPRADOR = False


def _frase(texto: str) -> str:
    """Primeira letra maiúscula e ponto final; capitalize() deixaria o resto minúsculo (\"r$\")."""
    return texto[:1].upper() + texto[1:] + '.'


def _hora(momento) -> str:
    return momento.astimezone().strftime('%d/%m/%Y %H:%M')


def _meses(inicio: tuple[int, int], fim: tuple[int, int]) -> dict[str, str]:
    """Opções 'AAAA-MM' → 'Mês de AAAA', de inicio a fim, inclusive."""
    opcoes, (ano, mes) = {}, inicio
    while (ano, mes) <= fim:
        opcoes[f'{ano}-{mes:02d}'] = f'{MESES[mes - 1].capitalize()} de {ano}'
        ano, mes = (ano + 1, 1) if mes == 12 else (ano, mes + 1)
    return opcoes


def _executar(fn, mensagem: str, dialogo=None):
    if notificar_erros(fn):
        if dialogo:
            dialogo.close()
        ui.notify(mensagem, type='positive')
        ui.navigate.reload()


# Ações: quem pode pedir o quê, agora


def outras_acoes(usuario: Usuario, registro: Registro, vinculo: Vinculo):
    eu = vinculo.membro
    if (
        eu.id not in (registro.vendedor_id, registro.comprador_id)
        or registro.estado not in ocorrencias.ABERTOS_A_OCORRENCIA
    ):
        return
    pode_pedir = not pedidos.em_aberto(registro)
    pode_problema = ocorrencias.pode_abrir(registro) is None
    if not pode_pedir and not pode_problema:
        return
    with ui.row().classes('w-full items-center gap-1'):
        ui.label('Outras ações:').classes('text-caption text-grey-7 q-mr-xs')
        if pode_pedir:
            if pedidos.antecipacao_possivel(registro):
                ui.button('Antecipar entrega', icon='fast_forward',
                          on_click=lambda: _dialogo_antecipacao(usuario, registro)).props('flat dense no-caps color=primary')  # fmt: skip
            ui.button('Pedir ajuste', icon='edit_calendar',
                      on_click=lambda: _dialogo_ajuste(usuario, registro)).props('flat dense no-caps color=primary')  # fmt: skip
            if TROCA_DE_COMPRADOR:
                ui.button('Trocar comprador', icon='swap_horiz',
                          on_click=lambda: _dialogo_troca(usuario, registro)).props('flat dense no-caps color=primary')  # fmt: skip
            ui.button('Propor distrato', icon='cancel_presentation',
                      on_click=lambda: _dialogo_distrato(usuario, registro, eu.id)).props('flat dense no-caps color=primary')  # fmt: skip
        if pode_problema:
            ui.button('Informar problema', icon='report',
                      on_click=lambda: _dialogo_problema(usuario, registro, eu.id)).props('flat dense no-caps color=negative')  # fmt: skip


# Pedido em andamento, histórico e ocorrência


def blocos(usuario: Usuario | None, registro: Registro, vinculo: Vinculo | None, operador=None):
    """Ocorrência aberta (com o encerrar do backoffice), pedido em andamento e o histórico dos pedidos."""
    if o := registro.ocorrencia_aberta():
        _bloco_ocorrencia(registro, o, operador)
    if p := registro.pedido_aberto():
        _bloco_pedido(usuario, registro, vinculo, p)
    encerrados = [p for p in registro.pedidos if p.situacao not in ('aguardando_resposta', 'em_assinatura')]
    fechadas = [o for o in registro.ocorrencias if o.encerrada_em]
    if encerrados or fechadas:
        with bloco('Ajustes, saídas e ocorrências anteriores'), ui.column().classes('gap-2 w-full'):
            for p in encerrados:
                with ui.row().classes('w-full items-center gap-2'):
                    ui.badge(SITUACAO[p.situacao], color=COR_SITUACAO[p.situacao])
                    ui.label(f'{p.numero} · {ROTULO[p.tipo]}: {pedidos.resumo(p, registro)}').classes('text-body2')
                    for d in p.envelope.documentos if p.envelope else []:
                        ui.link('PDF', f'/documentos/{d.id}', new_tab=True).classes('text-body2')
            for o in fechadas:
                ui.label(f'Ocorrência de {_hora(o.aberta_em)} ({ocorrencias.ROTULO[o.tipo].lower()}), encerrada: '
                         f'{o.resolucao}').classes('text-body2')  # fmt: skip


def _bloco_ocorrencia(registro: Registro, o, operador):
    with ui.card().classes('w-full bg-red-1').props('flat bordered'):
        with ui.row().classes('items-center gap-2'):
            ui.icon('report', color='negative', size='sm')
            ui.label('Em ocorrência').classes('text-subtitle1 text-weight-medium text-negative')
        ui.label(
            f'{o.aberta_por.nome} informou em {_hora(o.aberta_em)}: {ocorrencias.ROTULO[o.tipo].lower()}.'
        ).classes('text-body2')
        ui.label(f'"{o.descricao}"').classes('text-body2 text-italic')
        ui.label(
            'O backoffice do Clube fala com as duas partes em até 2 dias úteis e tenta um acordo. Sem acordo, a '
            'disputa vai para a arbitragem prevista no contrato, fora da plataforma. Até lá, o contrato fica parado.'
        ).classes('text-caption text-grey-8')
        if operador:
            ui.button('Encerrar ocorrência', icon='task_alt', on_click=lambda: _dialogo_encerrar(operador, o)).props(
                'unelevated no-caps color=negative'
            )


def _bloco_pedido(usuario: Usuario | None, registro: Registro, vinculo: Vinculo | None, p: Pedido):
    eu = vinculo.membro if vinculo else None
    with bloco(f'{ROTULO[p.tipo]} · {p.numero}'):
        with ui.row().classes('items-center gap-2'):
            ui.badge(SITUACAO[p.situacao], color=COR_SITUACAO[p.situacao])
            ui.label(
                f'Proposto por {p.proposto_por.nome}'
                + (f' ({p.proposto_por_usuario.nome})' if p.proposto_por.tipo_pessoa == TipoPessoa.PJ else '')
                + f' em {_hora(p.criado_em)}'
            ).classes('text-caption text-grey-7')
        ui.label(_frase(pedidos.resumo(p, registro))).classes('text-body1')
        if p.motivo:
            ui.label(f'Motivo: {p.motivo}').classes('text-body2 text-grey-8')
        for clausula in pedidos.clausulas(p, registro):
            ui.label(f'• {clausula}').classes('text-caption text-grey-8')

        if p.situacao == 'aguardando_resposta':
            outra = registro.comprador if p.proposto_por_membro_id == registro.vendedor_id else registro.vendedor
            with ui.row().classes('w-full items-center justify-end gap-2'):
                if eu and eu.id == outra.id and vinculo.assina and usuario:
                    ui.button('Recusar', on_click=lambda: _dialogo_recusa(usuario, p)).props(
                        'flat no-caps color=negative'
                    )
                    ui.button('Aceitar', icon='thumb_up',
                              on_click=lambda: _executar(lambda: _responder(usuario, p.id, True),
                                                         'Pedido aceito. Agora todos assinam.')).props('unelevated no-caps')  # fmt: skip
                elif eu and eu.id == p.proposto_por_membro_id and usuario:
                    ui.label(f'Aguardando {outra.nome} responder.').classes('text-body2 text-grey-8')
                    ui.button('Cancelar pedido', on_click=lambda: _executar(lambda: _cancelar(usuario, p.id),
                              'Pedido cancelado.')).props('flat no-caps color=negative')  # fmt: skip
                else:
                    ui.label(f'Aguardando quem assina por {outra.nome} responder.').classes('text-body2 text-grey-8')
            return

        # Em assinatura
        documento = 'distrato' if p.tipo == 'distrato' else 'aditivo'
        ui.separator()
        with ui.row().classes('gap-2'):
            for d in p.envelope.documentos:
                ui.button(f'Abrir {documento} (PDF)', icon='picture_as_pdf',
                          on_click=lambda d=d: ui.navigate.to(f'/documentos/{d.id}', new_tab=True)).props(
                    'outline no-caps color=secondary')  # fmt: skip
        for a in p.envelope.assinaturas:
            with ui.row().classes('items-center no-wrap gap-2'):
                ui.icon('check_circle' if a.assinado_em else 'radio_button_unchecked',
                        color='primary' if a.assinado_em else 'grey-6')  # fmt: skip
                pela = f' pela {a.membro.nome}' if a.membro.tipo_pessoa == TipoPessoa.PJ else ''
                quando = f'assinou em {_hora(a.assinado_em)}' if a.assinado_em else 'assinatura pendente'
                ui.label(f'{a.nome_assinante}{pela} · {quando}').classes('text-body2')
        minha = pedidos.minha_assinatura(p, eu.id, usuario.id) if eu and usuario else None
        with ui.row().classes('w-full justify-end'):
            if minha:
                ui.button(f'Assinar o {documento}', icon='draw',
                          on_click=lambda: _dialogo_assinar(usuario, p, documento, registro)).props('unelevated no-caps')  # fmt: skip
            else:
                ui.label('Aguardando as outras assinaturas.').classes('text-body2 text-grey-8')


def _responder(usuario, pedido_id, aceitar, motivo=''):
    with sessao() as s:
        pedidos.responder(s, usuario, pedido_id, aceitar, motivo)


def _cancelar(usuario, pedido_id):
    with sessao() as s:
        pedidos.cancelar(s, usuario, pedido_id)


# Diálogos


def _rodape(dialogo, rotulo: str, icone: str, enviar):
    with ui.row().classes('w-full justify-end'):
        ui.button('Voltar', on_click=dialogo.close).props('flat no-caps')
        ui.button(rotulo, icon=icone, on_click=enviar).props('unelevated no-caps')


def _propor(usuario: Usuario, registro: Registro, dados_fn, dialogo):
    def gravar():
        with sessao() as s:
            pedidos.propor(s, usuario, registro.id, dados_fn())

    _executar(gravar, 'Pedido enviado à outra parte.', dialogo)


def _cabecalho(titulo: str, registro: Registro, explicacao: str):
    ui.label(titulo).classes('text-h6')
    ui.label(f'{registro.numero} · {formatar_inteiro(registro.sacas)} sacas · R$ {formatar_reais(registro.preco_saca)} '
             f'por saca · entrega em {MESES[registro.entrega_mes - 1]} de {registro.entrega_ano} no {registro.armazem}.'
             ).classes('text-body2 text-grey-8')  # fmt: skip
    ui.label(explicacao).classes('text-caption text-grey-7')


def _mes_escolhido(valor: str | None) -> tuple[int | None, int | None]:
    if not valor:
        return None, None
    ano, mes = valor.split('-')
    return int(mes), int(ano)


def _dialogo_antecipacao(usuario: Usuario, registro: Registro):
    hoje = date.today()
    atual = (registro.entrega_ano, registro.entrega_mes)
    opcoes = _meses((hoje.year, hoje.month), atual)
    opcoes.pop(f'{atual[0]}-{atual[1]:02d}')
    with ui.dialog() as dialogo, ui.card().classes('w-full max-w-xl gap-3'):
        _cabecalho('Pedir liquidação antecipada', registro,
                   'Entregar e liquidar antes do mês combinado, com o mesmo preço e o mesmo armazém. A outra parte '
                   'precisa aceitar; depois, as duas assinam um aditivo de prazo.')  # fmt: skip
        mes = ui.select(opcoes, label='Entregar em').props('outlined').classes('w-full')
        motivo = ui.textarea('Motivo (opcional, a outra parte lê)').props('outlined autogrow').classes('w-full')

        def dados():
            m, a = _mes_escolhido(mes.value)
            return DadosPedido('antecipacao', motivo.value or '', entrega_mes=m, entrega_ano=a)

        _rodape(dialogo, 'Enviar pedido', 'send', lambda: _propor(usuario, registro, dados, dialogo))
    dialogo.open()


def _dialogo_ajuste(usuario: Usuario, registro: Registro):
    hoje = date.today()
    atual = (registro.entrega_ano, registro.entrega_mes)
    inicio = max(atual, (hoje.year, hoje.month))
    opcoes = _meses(inicio, (inicio[0] + 2, inicio[1]))
    with sessao() as s:
        por_regiao = armazens.ativos_por_regiao(s)
    armazens_opcoes = {f'{r}|{n}': f'{n} ({r})' for r, nomes in por_regiao.items() for n in nomes}
    with ui.dialog() as dialogo, ui.card().classes('w-full max-w-xl gap-3'):
        _cabecalho('Pedir prorrogação ou ajuste', registro,
                   'Mude o que precisar: prazo, armazém ou quantidade (até 5% para mais ou para menos). Vira um aditivo, '
                   'assinado pelas duas partes. A CPR registrada na B3 não muda: aditamento está fora do MVP.')  # fmt: skip
        mes = (
            ui.select(opcoes, label='Prazo de entrega', value=f'{atual[0]}-{atual[1]:02d}')
            .props('outlined')
            .classes('w-full')
        )
        armazem = ui.select(armazens_opcoes, label='Armazém de entrega',
                            value=f'{registro.regiao}|{registro.armazem}' if f'{registro.regiao}|{registro.armazem}'
                            in armazens_opcoes else None).props('outlined').classes('w-full')  # fmt: skip
        sacas = ui.number(f'Quantidade (hoje: {formatar_inteiro(registro.sacas)} sacas)', value=registro.sacas, min=1,
                          precision=0).props('outlined').classes('w-full')  # fmt: skip
        motivo = ui.textarea('Motivo (a outra parte lê)').props('outlined autogrow').classes('w-full')

        def dados():
            m, a = _mes_escolhido(mes.value)
            regiao, nome = (armazem.value or '|').split('|')
            return DadosPedido('ajuste', motivo.value or '', entrega_mes=m, entrega_ano=a, regiao=regiao or None,
                               armazem=nome or None, sacas=int(sacas.value) if sacas.value else None)  # fmt: skip

        _rodape(dialogo, 'Enviar pedido', 'send', lambda: _propor(usuario, registro, dados, dialogo))
    dialogo.open()


def _dialogo_troca(usuario: Usuario, registro: Registro):
    with sessao() as s:
        opcoes = {m.id: m.nome for m in membros.selecionaveis(s) if m.id not in registro.membro_ids()}
    with ui.dialog() as dialogo, ui.card().classes('w-full max-w-xl gap-3'):
        _cabecalho('Trocar o comprador', registro,
                   f'Outro membro assume no lugar de {registro.comprador.nome}, por aditivo: o contrato continua o '
                   'mesmo e o aditivo troca a parte. Assinam o vendedor, quem sai e quem assume. Trocar o vendedor '
                   'muda o emitente da CPR: aí é distrato e um registro novo.')  # fmt: skip
        entra = ui.select(opcoes, label='Quem assume', with_input=True).props('outlined').classes('w-full')
        motivo = ui.textarea('Motivo (a outra parte lê)').props('outlined autogrow').classes('w-full')

        def dados():
            return DadosPedido('troca_partes', motivo.value or '', entra_membro_id=entra.value)

        _rodape(dialogo, 'Pedir a troca', 'swap_horiz', lambda: _propor(usuario, registro, dados, dialogo))
    dialogo.open()


def _dialogo_distrato(usuario: Usuario, registro: Registro, meu_id: int):
    eu_vendo = meu_id == registro.vendedor_id
    with ui.dialog() as dialogo, ui.card().classes('w-full max-w-xl gap-3'):
        _cabecalho('Propor distrato', registro,
                   'Desfazer o contrato de comum acordo. Quem desiste paga à outra parte a diferença entre o preço do '
                   'contrato e o de mercado hoje, vezes a quantidade, fora da plataforma. Assinado o distrato, a CPR é '
                   'baixada na B3.')  # fmt: skip
        referencia = ui.number('Preço de referência hoje (R$ por saca)', value=float(registro.preco_saca), min=0.01,
                               precision=2).props('outlined').classes('w-full')  # fmt: skip
        quem = ui.radio(QUEM_PAGA, value='vendedor' if eu_vendo else 'comprador').props('inline')
        calculo = ui.label().classes('text-body1 text-weight-medium')
        motivo = ui.textarea('Motivo (a outra parte lê)').props('outlined autogrow').classes('w-full')
        aviso_simulado('O indicador de mercado (CEPEA, ICE...) ainda não foi escolhido: as partes combinam o preço.')

        def atualizar():
            if quem.value == 'ninguem' or not referencia.value:
                calculo.text = 'Nenhuma das partes paga nada à outra.' if quem.value == 'ninguem' else ''
                return
            dif = abs(Decimal(str(referencia.value)) - registro.preco_saca)
            calculo.text = (f'(R$ {formatar_reais(Decimal(str(referencia.value)))} − R$ {formatar_reais(registro.preco_saca)})'
                            f' × {formatar_inteiro(registro.sacas)} sacas = R$ {formatar_reais(dif * registro.sacas)}')  # fmt: skip

        referencia.on_value_change(atualizar)
        quem.on_value_change(atualizar)
        atualizar()

        def dados():
            ref = Decimal(str(referencia.value)) if referencia.value else None
            return DadosPedido('distrato', motivo.value or '', preco_referencia=ref, quem_paga=quem.value)

        _rodape(dialogo, 'Enviar proposta de distrato', 'send', lambda: _propor(usuario, registro, dados, dialogo))
    dialogo.open()


def _dialogo_problema(usuario: Usuario, registro: Registro, meu_id: int):
    from app.ui.publico.adesao import _upload

    lado = ocorrencias.lado(registro, meu_id)
    anexos: list[Arquivo] = []
    with ui.dialog() as dialogo, ui.card().classes('w-full max-w-xl gap-3'):
        ui.label('Informar problema').classes('text-h6')
        ui.label('Avise o Clube quando a outra parte não cumprir o contrato. Abre uma ocorrência para o backoffice, e '
                 'o contrato fica parado até ela ser encerrada.').classes('text-body2 text-grey-8')  # fmt: skip
        tipo = ui.radio(ocorrencias.TIPOS[lado]).classes('w-full')
        descricao = ui.textarea('Descreva o que aconteceu, com datas').props('outlined autogrow').classes('w-full')
        lista = ui.label().classes('text-caption text-grey-7')

        def guardar(arquivo: Arquivo):
            anexos.append(arquivo)
            lista.text = 'Anexos: ' + ', '.join(a.nome for a in anexos)

        _upload('Anexos (opcional): mensagens, comprovantes, laudos', guardar, multiplo=True)

        def enviar():
            def gravar():
                with sessao() as s:
                    ocorrencias.abrir(s, usuario, registro.id, tipo.value, descricao.value or '', anexos)

            _executar(gravar, 'Ocorrência aberta. O backoffice entra em contato.', dialogo)

        _rodape(dialogo, 'Abrir ocorrência', 'report', enviar)
    dialogo.open()


def _dialogo_recusa(usuario: Usuario, p: Pedido):
    with ui.dialog() as dialogo, ui.card().classes('w-full max-w-lg gap-3'):
        ui.label(f'Recusar {p.numero}').classes('text-h6')
        motivo = ui.textarea('Motivo (opcional, quem propôs lê)').props('outlined autogrow').classes('w-full')
        _rodape(dialogo, 'Recusar', 'thumb_down',
                lambda: _executar(lambda: _responder(usuario, p.id, False, motivo.value or ''), 'Pedido recusado.',
                                  dialogo))  # fmt: skip
    dialogo.open()


def _dialogo_assinar(usuario: Usuario, p: Pedido, documento: str, registro: Registro):
    def gravar():
        with sessao() as s:
            pedidos.assinar(s, usuario, p.id)

    with ui.dialog() as dialogo, ui.card().classes('w-full max-w-lg gap-3'):
        ui.label(f'Assinar o {documento} {p.numero}').classes('text-h6')
        ui.label(_frase(pedidos.resumo(p, registro))).classes('text-body2')
        aviso_simulado('Assinatura simulada. Na versão final, este passo abre o aplicativo do seu certificado digital.')
        _rodape(dialogo, 'Assinar (simulado)', 'draw', lambda: _executar(gravar, 'Assinatura registrada.', dialogo))
    dialogo.open()


def _dialogo_encerrar(operador: Usuario, o):
    def gravar():
        with sessao() as s:
            ocorrencias.encerrar(s, operador, o.id, resolucao.value or '')

    with ui.dialog() as dialogo, ui.card().classes('w-full max-w-lg gap-3'):
        ui.label('Encerrar ocorrência').classes('text-h6')
        ui.label('O contrato volta a seguir o caminho normal. As partes recebem a resolução por e-mail.').classes(
            'text-body2 text-grey-8'
        )
        resolucao = (
            ui.textarea('Resolução: o acordo feito, ou o encaminhamento à arbitragem')
            .props('outlined autogrow')
            .classes('w-full')
        )
        _rodape(dialogo, 'Encerrar', 'task_alt', lambda: _executar(gravar, 'Ocorrência encerrada.', dialogo))
    dialogo.open()
