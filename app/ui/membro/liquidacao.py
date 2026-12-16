"""Telas 10b, 24, 26 e 27: entrega, pagamento e liquidação, num bloco do detalhe do registro.

Cada ação aparece só para o lado certo e no momento certo; para os outros, o bloco diz o que se espera e de quem.
"""

from datetime import date
from decimal import Decimal

from fastapi import Response
from fastapi.responses import RedirectResponse
from nicegui import app, ui

from app.db import sessao
from app.domain.estados import Estado
from app.domain.formatos import formatar_inteiro, formatar_reais
from app.domain.models import Membro, Registro, TipoPessoa, Usuario, Vinculo
from app.services import liquidacao
from app.services.adesao import Arquivo
from app.services.erros import NaoEncontrado
from app.services.liquidacao import DadosEntrega, DadosPagamento
from app.ui.componentes import bloco, notificar_erros
from app.ui.tema import aviso_simulado, usuario_logado

POS_REGISTRO = (Estado.REGISTRADO, Estado.ENTREGUE, Estado.PAGO, Estado.LIQUIDADO, Estado.BAIXADO)
# Tudo o que já passou pela B3: o caminho normal e o distrato
COM_REGISTRO = (*POS_REGISTRO, Estado.DISTRATADO)
# "Em vigor" é o tempo entre o registro e o mês de entrega: o contrato corre como planejado
ETAPAS = ['Em vigor', 'Entrega', 'Pagamento', 'Liquidação', 'Baixa na B3']
ETAPAS_CLUBE = ETAPAS[:-1]  # sem CPR, não há baixa: o contrato termina na liquidação (15/12/2026)


@app.get('/comprovantes/{comprovante_id}')
def baixar_comprovante(comprovante_id: int):
    usuario = usuario_logado()
    if usuario is None:
        return RedirectResponse('/login')
    try:
        with sessao() as s:
            c = liquidacao.comprovante(s, usuario, comprovante_id)
    except NaoEncontrado:
        return Response('Comprovante não encontrado.', status_code=404)
    return Response(
        c.conteudo, media_type=c.content_type, headers={'Content-Disposition': f'inline; filename="{c.nome_arquivo}"'}
    )


def _etapa_atual(registro: Registro) -> int:
    """Índice da etapa em curso em ETAPAS (len(ETAPAS) quando tudo terminou)."""
    if registro.estado == Estado.REGISTRADO and liquidacao.quando_pode_entregar(registro):
        return 0  # antes do mês de entrega
    return 1 + POS_REGISTRO.index(registro.estado)


def _etapas(registro: Registro):
    em_curso = _etapa_atual(registro)
    etapas = ETAPAS if registro.com_cpr else ETAPAS_CLUBE
    # No celular a régua quebra linha e perde os traços; a partir de 600px, fica numa linha só
    with ui.row().classes('w-full items-center gap-x-1 gap-y-0 q-mb-sm'):
        for i, rotulo in enumerate(etapas):
            feita, atual = i < em_curso, i == em_curso
            cor = 'primary' if feita else ('accent' if atual else 'grey-5')
            ui.icon('check_circle' if feita else ('radio_button_checked' if atual else 'radio_button_unchecked'),
                    color=cor, size='sm')  # fmt: skip
            ui.label(rotulo).classes(f'text-body2 {"text-weight-medium" if atual else ""} text-{cor}')
            if i < len(etapas) - 1:
                ui.element('div').classes('col bg-grey-4 gt-xs').style('height: 1px; min-width: 12px')


def _situacao(registro: Registro):
    inicio, fim = liquidacao.mes_de_entrega(registro)
    with ui.column().classes('gap-1 w-full'):
        if registro.entregue_em:
            with ui.row().classes('items-center gap-2'):
                ui.label(
                    f'Entregue em {registro.entregue_em:%d/%m/%Y}: {formatar_inteiro(registro.sacas_entregues)} sacas '
                    f'no {registro.armazem}, recibo {registro.recibo_armazem}.'
                ).classes('text-body2')
                for c in registro.comprovantes:
                    ui.link('Ver recibo', f'/comprovantes/{c.id}', new_tab=True).classes('text-body2')
        else:
            ui.label(f'Entrega combinada: de {inicio:%d/%m} a {fim:%d/%m/%Y}, no {registro.armazem}.').classes(
                'text-body2'
            )
        if registro.adiantamento_total:
            ui.label('Pagamento adiantado integralmente ao vendedor, marcado no registro: a etapa de pagamento é '
                     'pulada.').classes('text-body2')  # fmt: skip
        elif registro.pagamento_adiantado:
            ui.label(
                f'Adiantado ao vendedor antes do registro: R$ {formatar_reais(registro.valor_adiantado)}.'
            ).classes('text-body2')
        for p in registro.pagamentos:
            ident = f' · {p.identificacao}' if p.identificacao else ''
            ui.label(f'Recebido R$ {formatar_reais(p.valor)} em {p.recebido_em:%d/%m/%Y}{ident}.').classes('text-body2')
        if (registro.pagamentos or registro.pagamento_adiantado) and (resta := liquidacao.saldo(registro)) > 0:
            ui.label(f'Saldo em aberto: R$ {formatar_reais(resta)}.').classes('text-body2 text-weight-medium')
        feitos = liquidacao.aceites(registro)
        if registro.estado in (Estado.PAGO, Estado.LIQUIDADO, Estado.BAIXADO):
            for m in (registro.vendedor, registro.comprador):
                a = feitos.get(m.id)
                texto = (f'{m.nome}: confirmou a liquidação em {a.em.astimezone():%d/%m/%Y %H:%M}'
                         + (f', por {a.usuario.nome}' if m.tipo_pessoa == TipoPessoa.PJ else '')
                         if a else f'{m.nome}: ainda não confirmou a liquidação')  # fmt: skip
                with ui.row().classes('items-center gap-2 no-wrap'):
                    ui.icon('check_circle' if a else 'radio_button_unchecked', color='primary' if a else 'grey-6')
                    ui.label(texto).classes('text-body2')
        if registro.estado == Estado.BAIXADO:
            ui.label(f'Baixa da CPR confirmada pela B3 em {registro.baixado_em.astimezone():%d/%m/%Y %H:%M}. '
                     'Contrato encerrado.').classes('text-body2 text-weight-medium')  # fmt: skip


def painel(usuario: Usuario | None, registro: Registro, vinculo: Vinculo | None):
    """Bloco de entrega e liquidação. Sem usuário (backoffice), só leitura."""
    from app.ui.membro.pedidos import outras_acoes

    if registro.estado == Estado.DISTRATADO:
        distrato = next((p for p in reversed(registro.pedidos) if p.tipo == 'distrato' and p.situacao == 'assinado'),
                        None)  # fmt: skip
        with bloco('Contrato distratado'):
            if distrato:
                ui.label(f'Desfeito de comum acordo pelo distrato {distrato.numero}, assinado em '
                         f'{distrato.concluido_em.astimezone():%d/%m/%Y}.').classes('text-body2')  # fmt: skip
            if registro.com_cpr:
                baixa = (f'Baixa da CPR confirmada pela B3 em {registro.baixado_em.astimezone():%d/%m/%Y %H:%M}.'
                         if registro.baixado_em else 'O Clube pediu a baixa da CPR na B3.')  # fmt: skip
                ui.label(baixa).classes('text-body2')
        return
    with bloco('Entrega e liquidação'):
        _etapas(registro)
        _situacao(registro)
        ui.separator()
        if registro.ocorrencia_aberta():
            ui.label('Contrato parado: há uma ocorrência aberta.').classes('text-body2 text-negative w-full text-right')
        else:
            _acao(usuario, registro, vinculo)
        if usuario and vinculo:
            outras_acoes(usuario, registro, vinculo)


def _acao(usuario: Usuario | None, registro: Registro, vinculo: Vinculo | None):
    eu: Membro | None = vinculo.membro if vinculo else None
    vendedor = eu is not None and eu.id == registro.vendedor_id
    espera = 'text-body2 text-grey-8'
    with ui.row().classes('w-full items-center justify-end gap-2'):
        if registro.estado == Estado.REGISTRADO:
            motivo = liquidacao.quando_pode_entregar(registro)
            if vendedor and usuario and not motivo:
                ui.label('O café já foi entregue no armazém?').classes(espera)
                ui.button('Informar entrega', icon='local_shipping',
                          on_click=lambda: _dialogo_entrega(usuario, registro)).props('unelevated no-caps')  # fmt: skip
            elif motivo:
                inicio, _ = liquidacao.mes_de_entrega(registro)
                quem = 'você informa' if vendedor else f'{registro.vendedor.nome} informa'
                ui.label(f'Contrato em vigor, dentro do planejado. A partir de {inicio:%d/%m/%Y}, {quem} a entrega no '
                         'armazém.').classes(espera)  # fmt: skip
            else:
                ui.label(
                    f'No mês de entrega: aguardando {registro.vendedor.nome} informar a entrega no armazém.'
                ).classes(espera)
        elif registro.estado == Estado.ENTREGUE:
            if vendedor and usuario:
                ui.label('O pagamento acontece fora da plataforma. Aqui você só confirma que recebeu.').classes(espera)
                ui.button('Confirmar recebimento', icon='payments',
                          on_click=lambda: _dialogo_pagamento(usuario, registro)).props('unelevated no-caps')  # fmt: skip
            else:
                ui.label(f'Aguardando {registro.vendedor.nome} confirmar o recebimento do pagamento.').classes(espera)
        elif registro.estado == Estado.PAGO:
            parte = eu is not None and eu.id in (registro.vendedor_id, registro.comprador_id)
            ja = eu is not None and eu.id in liquidacao.aceites(registro)
            if parte and not ja and usuario and vinculo.assina:
                ui.button('Confirmar liquidação', icon='task_alt',
                          on_click=lambda: _dialogo_liquidacao(usuario, registro, eu)).props('unelevated no-caps')  # fmt: skip
            elif parte and not ja and usuario:
                ui.label(f'Quem assina por {eu.nome} confirma a liquidação.').classes(espera)
            else:
                faltam = ', '.join(m.nome for m in liquidacao.faltam_confirmar(registro))
                ui.label(f'Aguardando {faltam} confirmar a liquidação.').classes(espera)
        elif registro.estado == Estado.LIQUIDADO:
            ui.label(
                'Contrato cumprido. O Clube pediu a baixa da CPR na B3; você não precisa fazer nada.'
                if registro.com_cpr
                else 'Contrato cumprido e encerrado.'
            ).classes(espera)
        else:
            ui.label('Contrato encerrado.').classes(espera)


def _executar(fn, mensagem: str, dialogo) -> None:
    if notificar_erros(fn):
        dialogo.close()
        ui.notify(mensagem, type='positive')
        ui.navigate.reload()


def _dialogo_entrega(usuario: Usuario, registro: Registro):
    from app.ui.publico.adesao import _upload

    inicio, fim = liquidacao.mes_de_entrega(registro)
    estado = {'arquivo': None}
    with ui.dialog() as dialogo, ui.card().classes('w-full max-w-xl gap-3'):
        ui.label('Informar entrega no armazém').classes('text-h6')
        ui.label(f'{registro.numero} · {formatar_inteiro(registro.sacas)} sacas no {registro.armazem}. '
                 f'Entre {inicio:%d/%m} e {min(fim, date.today()):%d/%m/%Y}.').classes('text-body2 text-grey-8')  # fmt: skip
        with ui.element('div').classes('grid grid-cols-1 sm:grid-cols-2 gap-4 w-full'):
            data = ui.input('Data da entrega', value=date.today().isoformat()).props('outlined type=date')
            sacas = ui.number('Sacas entregues', value=registro.sacas, min=0, precision=0).props('outlined')
        recibo = (
            ui.input('Número do recibo do armazém ou do certificado de depósito').props('outlined').classes('w-full')
        )
        rotulo = ui.label('Nenhum recibo anexado').classes('text-caption text-grey-7')

        def guardar(arquivo: Arquivo):
            estado['arquivo'] = arquivo
            rotulo.text = f'Recibo anexado: {arquivo.nome}'

        _upload('Recibo do armazém (PDF, JPG ou PNG, até 10 MB)', guardar)
        ui.label('O comprador é avisado. Com a entrega informada, o próximo passo é o pagamento.').classes(
            'text-caption text-grey-7'
        )

        def enviar():
            def gravar():
                with sessao() as s:
                    liquidacao.informar_entrega(
                        s, usuario, registro.id,
                        DadosEntrega(_data(data.value), int(sacas.value) if sacas.value is not None else None,
                                     recibo.value or '', estado['arquivo']),
                    )  # fmt: skip

            _executar(gravar, 'Entrega informada.', dialogo)

        with ui.row().classes('w-full justify-end'):
            ui.button('Voltar', on_click=dialogo.close).props('flat no-caps')
            ui.button('Informar entrega', icon='local_shipping', on_click=enviar).props('unelevated no-caps')
    dialogo.open()


def _dialogo_pagamento(usuario: Usuario, registro: Registro):
    aberto = liquidacao.saldo(registro)
    with ui.dialog() as dialogo, ui.card().classes('w-full max-w-xl gap-3'):
        ui.label('Confirmar recebimento do pagamento').classes('text-h6')
        antes = (f' Adiantado antes do registro: R$ {formatar_reais(registro.valor_adiantado)}.'
                 if registro.pagamento_adiantado else '')  # fmt: skip
        ui.label(f'Valor do contrato: R$ {formatar_reais(registro.valor_total)}.{antes} '
                 f'Em aberto: R$ {formatar_reais(aberto)}.').classes('text-body2 text-grey-8')  # fmt: skip
        with ui.element('div').classes('grid grid-cols-1 sm:grid-cols-2 gap-4 w-full'):
            valor = ui.number('Valor recebido (R$)', value=float(aberto), min=0.01, precision=2).props('outlined')
            data = ui.input('Data do recebimento', value=date.today().isoformat()).props('outlined type=date')
        identificacao = (
            ui.input('Identificação do pagamento (opcional)', placeholder='TED, PIX, boleto...')
            .props('outlined')
            .classes('w-full')
        )
        ui.label('Recebeu só uma parte? Informe o valor recebido: o restante fica em aberto.').classes(
            'text-caption text-grey-7'
        )

        def enviar():
            def gravar():
                with sessao() as s:
                    liquidacao.confirmar_pagamento(
                        s, usuario, registro.id,
                        DadosPagamento(Decimal(str(valor.value)) if valor.value else None, _data(data.value),
                                       identificacao.value or ''),
                    )  # fmt: skip

            _executar(gravar, 'Recebimento confirmado.', dialogo)

        with ui.row().classes('w-full justify-end'):
            ui.button('Voltar', on_click=dialogo.close).props('flat no-caps')
            ui.button('Confirmar recebimento', icon='payments', on_click=enviar).props('unelevated no-caps')
    dialogo.open()


def _dialogo_liquidacao(usuario: Usuario, registro: Registro, eu: Membro):
    with ui.dialog() as dialogo, ui.card().classes('w-full max-w-xl gap-3'):
        ui.label('Confirmar liquidação').classes('text-h6')
        pela = f', pela {eu.nome}' if eu.tipo_pessoa == TipoPessoa.PJ else ''
        declaracao = ui.checkbox(
            f'Declaro{pela} que o contrato {registro.numero} foi cumprido: o café foi entregue e o pagamento recebido. '
            'Não tenho nada a reclamar sobre este contrato.'
        )
        aviso_simulado(
            'Aceite simples, sem certificado digital (variação assumida, pendência 1.70).'
            + (' Com as duas partes, o Clube pede a baixa da CPR na B3.' if registro.com_cpr else '')
        )

        def enviar():
            def gravar():
                with sessao() as s:
                    liquidacao.confirmar_liquidacao(s, usuario, registro.id)

            _executar(gravar, 'Liquidação confirmada.', dialogo)

        with ui.row().classes('w-full justify-end'):
            ui.button('Voltar', on_click=dialogo.close).props('flat no-caps')
            ui.button('Confirmar liquidação', icon='task_alt', on_click=enviar).props(
                'unelevated no-caps'
            ).bind_enabled_from(declaracao, 'value')
    dialogo.open()


def _data(valor: str | None) -> date | None:
    try:
        return date.fromisoformat(valor or '')
    except ValueError:
        return None
