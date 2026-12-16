"""Telas 05, 05c, 06 e 07: o registro em três etapas. Cada etapa grava no banco ao avançar."""

from datetime import date
from decimal import Decimal

from fastapi import Response
from fastapi.responses import RedirectResponse
from nicegui import app, ui

from app.db import sessao
from app.domain.catalogos import KG_POR_SACA, MESES, ULTIMO_ANO_ENTREGA
from app.domain.estados import Estado
from app.domain.formatos import formatar_inteiro, formatar_reais
from app.domain.models import Membro, ModalidadeLiquidacao, Papel, PapelNoRegistro, Registro, TipoDocumento, Usuario
from app.services import armazens, documentos, envelopes, membros, parametros, registros
from app.services.erros import NaoEncontrado
from app.services.registros import DadosObjeto, DadosPartes
from app.ui.componentes import detalhes_registro, local_membro, notificar_erros, parte
from app.ui.membro.detalhe import detalhe
from app.ui.tema import pagina, titulo_pagina, usuario_logado

ETAPAS = ['Partes', 'Objeto, preço e entrega', 'Revisão']
ROTULOS_CURTOS = ['Partes', 'Objeto', 'Revisão']  # no stepper, para caber no celular


@pagina('/registros/novo', Papel.MEMBRO, 'Novo registro')
def novo(usuario: Usuario):
    editor(usuario, None, 1)


@pagina('/registros/{registro_id}', Papel.MEMBRO, 'Registro', ativo='/registros')
def abrir(usuario: Usuario, registro_id: int, etapa: int | None = None):
    try:
        with sessao() as s:
            registro = registros.obter(s, usuario, registro_id)
    except NaoEncontrado:
        titulo_pagina('Registro não encontrado', 'Ele não existe ou você não é parte dele.')
        ui.button('Voltar para meus registros', on_click=lambda: ui.navigate.to('/registros')).props('flat no-caps')
        return
    if registro.estado == Estado.RASCUNHO and registro.autor_id == usuario.id:
        if etapa is None:
            # Reabrir o rascunho leva para onde a pessoa parou
            etapa = 2 if registros.pendencias_objeto(registro) else 3
        editor(usuario, registro, min(max(etapa, 1), 3))
    else:
        detalhe(usuario, registro)


@app.get('/registros/{registro_id}/previa/{tipo}')
def previa_documento(registro_id: int, tipo: str):
    usuario = usuario_logado()
    if usuario is None:
        return RedirectResponse('/login')
    try:
        with sessao() as s:
            pdf, nome = documentos.previa(s, usuario, registro_id, TipoDocumento(tipo))
    except (NaoEncontrado, ValueError):
        return Response('Prévia indisponível: complete o rascunho primeiro.', status_code=404)
    return Response(pdf, media_type='application/pdf', headers={'Content-Disposition': f'inline; filename="{nome}"'})


def _ir(registro_id: int, etapa: int):
    ui.navigate.to(f'/registros/{registro_id}?etapa={etapa}')


def editor(usuario: Usuario, registro: Registro | None, etapa: int):
    with sessao() as s:
        eu = membros.do_usuario(s, usuario)
        pendentes = [r.numero for r in registros.listar(s, usuario) if _assinatura_pendente(r, eu.id, usuario.id)]

    if pendentes:
        # Novo registro é a página de entrada (reunião 5); o que espera a assinatura da pessoa não pode sumir
        plural = 'registros esperam' if len(pendentes) > 1 else 'registro espera'
        with (
            ui.card().classes('w-full bg-orange-1 q-pa-sm cursor-pointer').props('flat bordered')
            .on('click', lambda: ui.navigate.to('/registros')),
            ui.row().classes('items-center no-wrap gap-2'),
        ):  # fmt: skip
            ui.icon('draw', color='accent')
            ui.label(f'{len(pendentes)} {plural} a sua assinatura: {", ".join(pendentes)}. Ver meus registros →'
                     ).classes('text-body2 text-weight-medium text-secondary')  # fmt: skip

    if registro:
        with ui.row().classes('w-full items-center gap-2'):
            ui.link('Meus registros', '/registros').classes('text-primary')
            ui.label('›').classes('text-grey-6')
            ui.label(registro.numero).classes('text-grey-8')
    titulo_pagina(
        f'Novo registro — {ETAPAS[etapa - 1].lower()}',
        'Formalize um contrato de café entre membros do Clube: partes, objeto e revisão. Depois, todas as partes '
        'assinam e o registro segue para a B3.'
        if etapa == 1 and registro is None
        else None,
    )

    stepper = ui.stepper(value=ROTULOS_CURTOS[etapa - 1]).props(
        'flat alternative-labels active-color=primary done-color=primary'
    )
    stepper.classes('w-full bg-transparent')
    with stepper:
        for i, nome in enumerate(ROTULOS_CURTOS, start=1):
            with ui.step(nome).props(f':done="{str(i < etapa).lower()}"').classes('q-pa-none'):
                if i != etapa:
                    continue
                if etapa == 1:
                    etapa_partes(usuario, registro, eu)
                elif registro is None:
                    ui.navigate.to('/registros/novo')
                elif etapa == 2:
                    etapa_objeto(usuario, registro)
                else:
                    etapa_revisao(usuario, registro)


def _assinatura_pendente(r: Registro, membro_id: int, usuario_id: int) -> bool:
    return r.estado == Estado.AGUARDANDO_ASSINATURAS and bool(
        envelopes.minha_pendente(r.envelopes[-1], membro_id, usuario_id)
    )


CORRETORES = {
    'nenhum': 'Sem corretor',
    'um': 'Um corretor para os dois lados',
    'separados': 'Um corretor para cada lado, ou só para um lado',
}


def etapa_partes(usuario: Usuario, registro: Registro | None, eu: Membro):
    """Tela 05/05c. A outra parte é encontrada pelo CPF ou CNPJ exato, sem lista nem sugestão (reunião 5)."""
    if registro:
        cv, cc = registro.corretor_vendedor, registro.corretor_comprador
        arranjo = 'nenhum' if not (cv or cc) else 'um' if cv and cc and cv.id == cc.id else 'separados'
        estado = {
            'papel': registro.papel_autor,
            'vendedor': registro.vendedor,
            'comprador': registro.comprador,
            'cv': cv,
            'cc': cc,
            'arranjo': arranjo,
            'meu_lado': 'vendedor' if cv and cv.id == eu.id else 'comprador',
        }
    else:
        # Corretor logado já vem com "Sou o corretor" marcado (reunião 4)
        papel = PapelNoRegistro.CORRETOR if eu.corretor else PapelNoRegistro.VENDEDOR
        estado = {
            'papel': papel,
            'vendedor': None,
            'comprador': None,
            'cv': None,
            'cc': None,
            'arranjo': 'um' if eu.corretor else 'nenhum',
            'meu_lado': 'vendedor',
        }

    papeis = {PapelNoRegistro.VENDEDOR: 'Sou o vendedor', PapelNoRegistro.COMPRADOR: 'Sou o comprador'}
    if not eu.pode_vender:  # habilitação do backoffice (15/12/2026)
        papeis.pop(PapelNoRegistro.VENDEDOR)
        if estado['papel'] == PapelNoRegistro.VENDEDOR:
            estado['papel'] = PapelNoRegistro.COMPRADOR
    if eu.corretor:
        papeis[PapelNoRegistro.CORRETOR] = 'Sou o corretor'

    def trocar_papel(e):
        estado['papel'] = e.value
        sou_corretor = e.value == PapelNoRegistro.CORRETOR
        # Ninguém ocupa dois papéis: o autor sai do lugar que tinha antes
        for chave in ('vendedor', 'comprador', 'cv', 'cc'):
            if estado[chave] is not None and estado[chave].id == eu.id:
                estado[chave] = None
        if sou_corretor and estado['arranjo'] == 'nenhum':
            estado['arranjo'] = 'um'
        campos.refresh()

    with ui.card().classes('w-full'):
        ui.label('Seu papel neste contrato').classes('text-subtitle1 text-weight-medium text-primary')
        ui.label('As outras partes precisam ser membros do Clube.').classes('text-body2 text-grey-8')
        ui.radio(papeis, value=estado['papel'], on_change=trocar_papel)

    def busca(rotulo: str, chave: str, so_corretor: bool = False):
        so_vendedor = chave == 'vendedor'
        """Mostra o membro escolhido, ou a busca por nome ou CPF/CNPJ. Os resultados só aparecem depois de buscar:
        o membro nunca vê a lista de todos os membros do Clube (reunião 5)."""
        escolhido = estado[chave]
        if escolhido is not None:
            with ui.row().classes('w-full items-start justify-between no-wrap'):
                parte(rotulo, escolhido)
                ui.button('Trocar', icon='swap_horiz', on_click=lambda: (estado.update({chave: None}), campos.refresh())
                          ).props('flat dense no-caps color=accent')  # fmt: skip
            return
        with ui.column().classes('w-full gap-1'):
            with ui.row().classes('w-full items-start no-wrap gap-2'):
                termo = ui.input(f'{rotulo} — nome, CPF ou CNPJ').props('outlined clearable').classes('col')
                botao = ui.button('Buscar', icon='search').props('unelevated no-caps').classes('q-mt-sm')
            resultados = ui.column().classes('w-full gap-1')

        def escolher(m: Membro):
            estado[chave] = m
            campos.refresh()

        def buscar():
            resultados.clear()
            texto = (termo.value or '').strip()
            if len(texto) < membros.MINIMO_BUSCA:
                ui.notify(f'Digite ao menos {membros.MINIMO_BUSCA} letras do nome, ou o CPF/CNPJ.', type='warning',
                          position='top')  # fmt: skip
                return
            with sessao() as s:
                achados = [
                    m for m in membros.buscar(s, texto)
                    if m.id != eu.id and (m.corretor or not so_corretor) and (m.pode_vender or not so_vendedor)
                ]  # fmt: skip
            with resultados:
                if not achados:
                    quem = 'corretor' if so_corretor else ('vendedor habilitado' if so_vendedor else 'membro')
                    ui.label(f'Nenhum {quem} apto encontrado. A outra parte precisa ser membro do Clube, com os '
                             'termos aceitos.').classes('text-caption text-grey-7')  # fmt: skip
                for m in achados:
                    with (
                        ui.card().classes('w-full q-pa-sm cursor-pointer hover:shadow-md').props('flat bordered')
                        .on('click', lambda m=m: escolher(m)),
                        ui.row().classes('w-full items-center justify-between no-wrap'),
                    ):  # fmt: skip
                        with ui.column().classes('gap-0'):
                            ui.label(m.nome).classes('text-body1')
                            ui.label(f'{local_membro(m)}').classes('text-caption text-grey-7')
                        ui.button('Escolher', on_click=lambda m=m: escolher(m)).props('flat dense no-caps')

        termo.on('keydown.enter', buscar)
        botao.on_click(buscar)

    @ui.refreshable
    def campos():
        papel = estado['papel']
        sou_corretor = papel == PapelNoRegistro.CORRETOR
        with ui.card().classes('w-full gap-4'):
            ui.label('Vendedor e comprador').classes('text-subtitle1 text-weight-medium text-primary')
            if papel == PapelNoRegistro.VENDEDOR:
                parte('Você, vendedor', eu)
                busca('Comprador', 'comprador')
            elif papel == PapelNoRegistro.COMPRADOR:
                busca('Vendedor', 'vendedor')
                parte('Você, comprador', eu)
            else:
                ui.label('Você preenche e media; vendedor e comprador assinam, cada um com o próprio certificado.'
                         ).classes('text-body2 text-grey-8')  # fmt: skip
                busca('Vendedor', 'vendedor')
                busca('Comprador', 'comprador')

        with ui.card().classes('w-full gap-3'):
            ui.label('Corretores' if sou_corretor else 'Corretores (opcional)').classes(
                'text-subtitle1 text-weight-medium text-primary'
            )
            ui.label('Até dois: um do vendedor e um do comprador. O mesmo corretor pode atender os dois lados. '
                     'Cada corretor assina o contrato como interveniente.').classes('text-body2 text-grey-8')  # fmt: skip
            opcoes = {k: v for k, v in CORRETORES.items() if not (sou_corretor and k == 'nenhum')}
            ui.radio(opcoes, value=estado['arranjo'],
                     on_change=lambda e: (estado.update(arranjo=e.value), campos.refresh()))  # fmt: skip
            if estado['arranjo'] == 'um':
                if sou_corretor:
                    parte('Você, corretor dos dois lados', eu)
                else:
                    busca('Corretor dos dois lados', 'cv', so_corretor=True)
            elif estado['arranjo'] == 'separados':
                if sou_corretor:
                    ui.radio({'vendedor': 'Atendo o vendedor', 'comprador': 'Atendo o comprador'},
                             value=estado['meu_lado'],
                             on_change=lambda e: (estado.update(meu_lado=e.value, cv=None, cc=None), campos.refresh())
                             ).props('inline')  # fmt: skip
                    outro = 'comprador' if estado['meu_lado'] == 'vendedor' else 'vendedor'
                    parte(f'Você, corretor do {estado["meu_lado"]}', eu)
                    busca(f'Corretor do {outro} (opcional)', 'cc' if outro == 'comprador' else 'cv', so_corretor=True)
                else:
                    busca('Corretor do vendedor (opcional)', 'cv', so_corretor=True)
                    busca('Corretor do comprador (opcional)', 'cc', so_corretor=True)

    campos()

    def _id(m: Membro | None) -> int | None:
        return m.id if m is not None else None

    def dados() -> DadosPartes:
        papel = estado['papel']
        sou_corretor = papel == PapelNoRegistro.CORRETOR
        cv, cc = _id(estado['cv']), _id(estado['cc'])
        if estado['arranjo'] == 'nenhum':
            cv = cc = None
        elif estado['arranjo'] == 'um':
            cv = cc = eu.id if sou_corretor else cv
        elif sou_corretor:
            if estado['meu_lado'] == 'vendedor':
                cv = eu.id
            else:
                cc = eu.id
        return DadosPartes(
            papel_autor=papel,
            vendedor_id=eu.id if papel == PapelNoRegistro.VENDEDOR else _id(estado['vendedor']),
            comprador_id=eu.id if papel == PapelNoRegistro.COMPRADOR else _id(estado['comprador']),
            corretor_vendedor_id=cv,
            corretor_comprador_id=cc,
        )

    def continuar():
        if estado['arranjo'] != 'nenhum' and not any((dados().corretor_vendedor_id, dados().corretor_comprador_id)):
            ui.notify('Informe o corretor, ou marque "Sem corretor".', type='warning', position='top')
            return
        resultado = {}

        def gravar():
            with sessao() as s:
                if registro is None:
                    resultado['id'] = registros.criar_rascunho(s, usuario, dados()).id
                else:
                    resultado['id'] = registros.salvar_partes(s, usuario, registro.id, dados()).id

        if notificar_erros(gravar):
            _ir(resultado['id'], 2)

    with ui.row().classes('w-full justify-between'):
        ui.button('Ver meus registros', on_click=lambda: ui.navigate.to('/registros')).props('flat no-caps')
        ui.button('Continuar', on_click=continuar).props('unelevated no-caps icon-right=arrow_forward')


def etapa_objeto(usuario: Usuario, registro: Registro):
    hoje = date.today()
    # Sem CPR não há prazo máximo; a lista só precisa de um fim (o limite da CPR é validado no servidor)
    anos = list(range(hoje.year, max(ULTIMO_ANO_ENTREGA, hoje.year + 5) + 1))
    with sessao() as s:
        por_regiao = armazens.ativos_por_regiao(s)
        mostrar_adiantamento = parametros.pagamento_adiantado(s)
    pode_cpr = registros.pode_ter_cpr(registro)
    # Armazém suspenso ou descredenciado depois de escolhido: some da lista e o membro escolhe outro
    regiao_atual = registro.regiao if registro.regiao in por_regiao else None
    armazem_atual = registro.armazem if registro.armazem in por_regiao.get(regiao_atual, []) else None

    # CPR só quando o vendedor é habilitado pelo backoffice; sem ela, o contrato fica registrado no Clube (15/12/2026)
    com_cpr = {'value': registro.com_cpr and pode_cpr}
    if pode_cpr:
        with ui.card().classes('w-full'):
            ui.label('Onde registrar').classes('text-subtitle1 text-weight-medium text-primary')
            escolha = ui.radio(
                {'clube': 'No Clube, só com o contrato', 'b3': 'Na B3, com CPR emitida pelo vendedor'},
                value='b3' if com_cpr['value'] else 'clube',
                on_change=lambda e: com_cpr.update(value=e.value == 'b3'),
            )
            ui.label(f'{registro.vendedor.nome} pode emitir CPR. Com CPR, a entrega vai no máximo até dezembro de '
                     f'{ULTIMO_ANO_ENTREGA} e o registro passa pela B3.').classes('text-caption text-grey-7')  # fmt: skip
            escolha.props('inline')

    with ui.card().classes('w-full'):
        ui.label('Quantidade e preço').classes('text-subtitle1 text-weight-medium text-primary')
        with ui.element('div').classes('grid grid-cols-1 sm:grid-cols-2 gap-4 w-full'):
            sacas = ui.number('Quantidade em sacas de 60 kg', value=registro.sacas, min=1, precision=0)
            preco_atual = float(registro.preco_saca) if registro.preco_saca is not None else None
            preco = ui.number('Preço por saca (R$)', value=preco_atual, min=0.01, precision=2)
            sacas.props('outlined')
            preco.props('outlined')
        total = ui.label().classes('text-body1')

        def atualizar_total():
            if sacas.value and preco.value:
                valor = Decimal(str(preco.value)) * int(sacas.value)
                peso = formatar_inteiro(int(sacas.value) * KG_POR_SACA)
                total.text = f'Peso total: {peso} kg · Valor total do contrato: R$ {formatar_reais(valor)}'
            else:
                total.text = 'Informe quantidade e preço para ver o valor total.'

        sacas.on_value_change(atualizar_total)
        preco.on_value_change(atualizar_total)
        atualizar_total()

    with ui.card().classes('w-full'):
        ui.label('Entrega').classes('text-subtitle1 text-weight-medium text-primary')
        with ui.element('div').classes('grid grid-cols-1 sm:grid-cols-2 gap-4 w-full'):
            regiao = ui.select(list(por_regiao), label='Região', value=regiao_atual).props('outlined')
            # Com busca: a lista de armazéns credenciados pode crescer (reunião 5)
            armazem = ui.select(
                por_regiao.get(regiao_atual, []), label='Armazém de entrega', value=armazem_atual, with_input=True
            ).props('outlined')
            mes = ui.select({i: m.capitalize() for i, m in enumerate(MESES, 1)}, label='Mês de entrega')
            ano = ui.select(anos, label='Ano de entrega')
            mes.props('outlined').set_value(registro.entrega_mes)
            ano.props('outlined').set_value(registro.entrega_ano)
        with ui.column().classes('w-full gap-0'):
            if registro.armazem and armazem_atual is None:
                ui.label(f'{registro.armazem} não está mais credenciado no Clube. Escolha outro armazém.').classes(
                    'text-caption text-negative'
                )
            ui.label('Só armazéns gerais credenciados: guardam o café e não negociam.').classes(
                'text-caption text-grey-7'
            )
        ui.label('A entrega pode acontecer em qualquer dia do mês de referência.').classes('text-caption text-grey-7')
        # Liquidação sempre física, com entrega em armazém (reunião 5): as outras modalidades saíram do formulário
        ui.label('Liquidação física: o café é entregue no armazém escolhido.').classes('text-caption text-grey-7')

        def trocar_regiao(e):
            armazem.set_options(por_regiao.get(e.value, []), value=None)

        regiao.on_value_change(trocar_regiao)

    with ui.card().classes('w-full') as cartao_adiantamento:
        cartao_adiantamento.set_visibility(mostrar_adiantamento)
        ui.label('Pagamento adiantado').classes('text-subtitle1 text-weight-medium text-primary')
        ui.label('O comprador já pagou alguma coisa ao vendedor antes deste registro?').classes(
            'text-body2 text-grey-8'
        )
        if not registro.pagamento_adiantado:
            atual = 'nao'
        elif registro.adiantamento_total:
            atual = 'total'
        else:
            atual = 'parcial'
        adiantamento = ui.radio(
            {'nao': 'Não', 'total': 'Sim, o valor total', 'parcial': 'Sim, uma parte'}, value=atual
        ).props('inline')
        valor_adiantado = (
            ui.number(
                'Valor adiantado (R$)',
                value=float(registro.valor_adiantado) if atual == 'parcial' and registro.valor_adiantado else None,
                min=0.01,
                precision=2,
            )
            .props('outlined')
            .classes('w-full sm:w-80')
        )
        valor_adiantado.bind_visibility_from(adiantamento, 'value', backward=lambda v: v == 'parcial')
        ui.label(
            'O valor adiantado abate do saldo na etapa de pagamento; adiantado o total, a etapa é pulada.'
        ).classes('text-caption text-grey-7')

    def gravar() -> Registro:
        with sessao() as s:
            return registros.salvar_objeto(
                s,
                usuario,
                registro.id,
                DadosObjeto(
                    com_cpr=com_cpr['value'],
                    sacas=int(sacas.value) if sacas.value else None,
                    preco_saca=Decimal(str(preco.value)).quantize(Decimal('0.01')) if preco.value else None,
                    regiao=regiao.value,
                    armazem=armazem.value,
                    entrega_mes=mes.value,
                    entrega_ano=ano.value,
                    adiantamento=adiantamento.value,
                    valor_adiantado=Decimal(str(valor_adiantado.value)).quantize(Decimal('0.01'))
                    if adiantamento.value == 'parcial' and valor_adiantado.value
                    else None,
                    modalidade=ModalidadeLiquidacao.FISICA,
                ),
            )

    def continuar():
        atualizado = gravar()
        if pendencias := registros.pendencias_objeto(atualizado):
            ui.notify(' '.join(pendencias), type='warning', multi_line=True, position='top')
            return
        _ir(registro.id, 3)

    def salvar_e_sair():
        gravar()
        ui.navigate.to('/registros')

    with ui.row().classes('w-full items-center'):
        ui.button('Voltar para partes', icon='arrow_back', on_click=lambda: (gravar(), _ir(registro.id, 1))).props(
            'flat no-caps'
        )
        ui.space()
        ui.button('Salvar rascunho e sair', on_click=salvar_e_sair).props('flat no-caps')
        ui.button('Continuar para revisão', on_click=continuar).props('unelevated no-caps icon-right=arrow_forward')


def etapa_revisao(usuario: Usuario, registro: Registro):
    if pendencias := registros.pendencias_objeto(registro):
        _ir(registro.id, 2)
        ui.notify(' '.join(pendencias), type='warning', multi_line=True, position='top')
        return

    ui.label(
        'Confira os dados. Depois que o envelope for assinado, qualquer correção exige envelope novo '
        'e nova assinatura de todas as partes.'
    ).classes('text-body2 text-grey-8')
    detalhes_registro(registro, corrigir=lambda etapa: _ir(registro.id, etapa))

    with ui.card().classes('w-full'):
        ui.label('Contrato e CPR' if registro.com_cpr else 'Contrato').classes(
            'text-subtitle1 text-weight-medium text-primary'
        )
        ui.label(
            'Contrato de compra e venda de café a termo (simulado, sem valor jurídico) e CPR de liquidação física '
            '(documento-padrão do Clube, CPR V.1). Confira os dois, já com os dados deste registro, antes de '
            'enviar para assinatura.'
            if registro.com_cpr
            else 'Contrato de compra e venda de café a termo (simulado, sem valor jurídico), registrado no Clube. '
            'Confira, já com os dados deste registro, antes de enviar para assinatura.'
        ).classes('text-body2')
        with ui.row().classes('gap-2'):
            tipos = ((TipoDocumento.CONTRATO, 'contrato'), (TipoDocumento.CPR, 'CPR'))
            for tipo, nome in tipos[: 2 if registro.com_cpr else 1]:
                ui.button(
                    f'Ver prévia do {nome}' if tipo == TipoDocumento.CONTRATO else f'Ver prévia da {nome}',
                    icon='picture_as_pdf',
                    on_click=lambda t=tipo: ui.navigate.to(f'/registros/{registro.id}/previa/{t.value}', new_tab=True),
                ).props('outline no-caps color=secondary')

    def descartar():
        with ui.dialog() as dialogo, ui.card():
            ui.label(f'Descartar o rascunho {registro.numero}?').classes('text-h6')
            ui.label('Ele sai da sua lista de registros. Essa ação não pode ser desfeita.')
            with ui.row().classes('w-full justify-end'):
                ui.button('Manter', on_click=dialogo.close).props('flat no-caps')

                def confirmar():
                    with sessao() as s:
                        registros.descartar(s, usuario, registro.id)
                    ui.navigate.to('/registros')

                ui.button('Descartar', on_click=confirmar).props('unelevated no-caps color=negative')
        dialogo.open()

    with ui.row().classes('w-full items-center'):
        ui.button('Descartar rascunho', icon='delete_outline', on_click=descartar).props('flat no-caps color=negative')
        ui.space()
        ui.button('Salvar e sair', on_click=lambda: ui.navigate.to('/registros')).props('flat no-caps')
        ui.button(
            'Gerar envelope para assinatura', icon='draw', on_click=lambda: gerar_envelope(usuario, registro)
        ).props('unelevated no-caps')


def gerar_envelope(usuario: Usuario, registro: Registro):
    resultado = {}

    def executar():
        with sessao() as s:
            resultado['erros'] = envelopes.gerar_envelope(s, usuario, registro.id)

    if not notificar_erros(executar):
        return
    if not resultado['erros']:
        ui.navigate.to(f'/registros/{registro.id}')
        return

    # Pré-validação barrou (T-08): nada foi enviado às partes, o registro continua em rascunho
    with ui.dialog() as dialogo, ui.card().classes('max-w-lg'):
        ui.label('O envelope não foi gerado').classes('text-h6')
        ui.label(
            'Antes de enviar para assinatura, conferimos os dados com as regras da B3. Estes pontos precisam '
            'ser resolvidos. Nada foi enviado às outras partes.'
        ).classes('text-body2')
        with ui.column().classes('gap-1 q-my-sm'):
            for erro in resultado['erros']:
                with ui.row().classes('no-wrap items-start gap-2'):
                    ui.icon('error_outline', color='negative').classes('q-mt-xs')
                    ui.label(erro)
        with ui.row().classes('w-full justify-end'):
            ui.button('Entendi', on_click=dialogo.close).props('unelevated no-caps')
    dialogo.open()
