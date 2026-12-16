"""Tela 18: armazéns gerais credenciados, com cadastro direto pelo backoffice (o pedido com proponentes, 18b,
espera a pendência 1.37)."""

from datetime import date
from html import escape

from nicegui import ui

from app.db import sessao
from app.domain.formatos import formatar_documento, formatar_inteiro
from app.domain.models import Armazem, Papel, SituacaoArmazem, Usuario
from app.services import armazens, eventos
from app.services.armazens import ROTULO, DadosArmazem
from app.services.erros import NaoEncontrado
from app.ui.componentes import aviso, bloco, botao, cabecalho, indicador, notificar_erros, selo_estado, vazio
from app.ui.tema import pagina

S = SituacaoArmazem
CLASSE = {S.ATIVO: 'registrado', S.SUSPENSO: 'aguardando', S.DESCREDENCIADO: 'distratado'}
FILTROS = {'todos': 'Todos', S.ATIVO: 'Ativos', S.SUSPENSO: 'Suspensos', S.DESCREDENCIADO: 'Descredenciados'}


def _hora(momento) -> str:
    return momento.astimezone().strftime('%d/%m/%Y %H:%M')


def _capacidade(a: Armazem) -> str:
    return f'{formatar_inteiro(a.capacidade_sacas)} sacas' if a.capacidade_sacas else '—'


def selo(situacao: SituacaoArmazem):
    ui.html(f'<span class="cc-selo {CLASSE[situacao]}">{escape(ROTULO[situacao])}</span>')


def _cartao(a: Armazem, entregas: int):
    with ui.element('a').classes(f'cc-armazem {CLASSE[a.situacao]}').props(f'href="/backoffice/armazens/{a.id}"'):
        with ui.row().classes('w-full items-start no-wrap gap-2'):
            with ui.column().classes('col gap-0'):
                ui.label(a.nome).classes('nome')
                ui.label(a.razao_social).classes('razao')
            selo(a.situacao)
        with ui.row().classes('items-center gap-4 detalhes'):
            with ui.row().classes('items-center no-wrap gap-1'):
                ui.icon('place', size='16px')
                ui.label(f'{a.cidade}/{a.uf}')
            with ui.row().classes('items-center no-wrap gap-1'):
                ui.icon('inventory_2', size='16px')
                ui.label(_capacidade(a))
            with ui.row().classes('items-center no-wrap gap-1'):
                ui.icon('description', size='16px')
                ui.label(f'{entregas} registro{"s" if entregas != 1 else ""}')
        if a.situacao != S.ATIVO and a.motivo_situacao:
            ui.label(f'Motivo: {a.motivo_situacao}').classes('motivo')


@pagina('/backoffice/armazens', Papel.OPERADOR, 'Armazéns')
def tela_armazens(operador: Usuario):
    with sessao() as s:
        todos = armazens.listar(s, operador)
        entregas = armazens.entregas_por_armazem(s, operador)

    acoes = cabecalho(
        'Armazéns gerais credenciados',
        'Local de entrega do café. O registro escolhe a região e depois um armazém ativo dela. Armazém geral só '
        'armazena: não compra nem vende, e credenciar não o torna membro.',
    )
    with acoes:
        botao('Credenciar armazém', lambda: ui.navigate.to('/backoffice/armazens/novo'), icone_nome='add_business')

    ativos = [a for a in todos if a.situacao == S.ATIVO]
    capacidade = sum(a.capacidade_sacas or 0 for a in ativos)
    with ui.element('div').classes('cc-indicadores w-full'):
        indicador('Armazéns ativos', str(len(ativos)), 'aparecem no formulário de registro')
        indicador('Regiões atendidas', str(len({a.regiao for a in ativos})), 'com pelo menos um ativo')
        indicador('Capacidade declarada', formatar_inteiro(capacidade), 'sacas, somando os ativos')
        fora = len(todos) - len(ativos)
        indicador('Fora do formulário', str(fora), 'suspensos ou descredenciados', tom='atencao' if fora else '')

    estado = {'filtro': 'todos', 'busca': ''}

    def passa(a: Armazem) -> bool:
        termo = estado['busca'].strip().lower()
        texto = f'{a.nome} {a.razao_social} {a.cidade} {a.uf} {a.regiao} {a.cnpj}'.lower()
        return (estado['filtro'] == 'todos' or a.situacao == estado['filtro']) and (not termo or termo in texto)

    @ui.refreshable
    def filtros():
        with ui.row().classes('items-center gap-2 w-full'):
            for chave, rotulo in FILTROS.items():
                n = sum(1 for a in todos if chave == 'todos' or a.situacao == chave)
                ativo = chave == estado['filtro']
                b = ui.button(f'{rotulo} · {n}', on_click=lambda c=chave: escolher(c)).props(
                    f'no-caps rounded dense {"unelevated color=primary" if ativo else "outline color=dark"}'
                )
                b.props(f'aria-pressed={"true" if ativo else "false"}')

    @ui.refreshable
    def resultado():
        achados = [a for a in todos if passa(a)]
        if not achados:
            vazio('Nenhum armazém com esse filtro.' if todos else 'Nenhum armazém credenciado ainda.')
            return
        for regiao in sorted({a.regiao for a in achados}):
            da_regiao = [a for a in achados if a.regiao == regiao]
            with ui.element('section').classes('cc-pilha apertada w-full'):
                with ui.row().classes('items-baseline gap-2'):
                    ui.label(regiao).classes('cc-secao-titulo')
                    n_ativos = sum(1 for a in da_regiao if a.situacao == S.ATIVO)
                    n = len(da_regiao)
                    ui.label(
                        f'{n} {"armazéns" if n != 1 else "armazém"} · {n_ativos} {"ativos" if n_ativos != 1 else "ativo"}'
                    ).classes('text-caption text-grey-7')
                with ui.element('div').classes('cc-armazens'):
                    for a in da_regiao:
                        _cartao(a, entregas.get(a.id, 0))

    def escolher(chave):
        estado['filtro'] = chave
        filtros.refresh()
        resultado.refresh()

    def buscar(e):
        estado['busca'] = e.value or ''
        resultado.refresh()

    with ui.element('div').classes('cc-pilha w-full'):
        ui.input(placeholder='Buscar por nome, razão social, município, região ou CNPJ', on_change=buscar).props(
            'outlined dense clearable prepend-icon=search'
        ).classes('w-full')
        filtros()
        with ui.element('div').classes('cc-pilha larga w-full'):
            resultado()


@pagina('/backoffice/armazens/novo', Papel.OPERADOR, 'Credenciar armazém')
def novo_armazem(operador: Usuario):
    formulario(operador, None)


@pagina('/backoffice/armazens/{armazem_id}', Papel.OPERADOR, 'Armazém')
def ver_armazem(operador: Usuario, armazem_id: int):
    formulario(operador, armazem_id)


def formulario(operador: Usuario, armazem_id: int | None):
    novo = armazem_id is None
    a = None
    with sessao() as s:
        regioes = armazens.regioes(s)
        if not novo:
            try:
                a = armazens.obter(s, operador, armazem_id)
            except NaoEncontrado:
                cabecalho('Armazém não encontrado', trilha=[('Armazéns', '/backoffice/armazens')])
                return
            entregas = armazens.registros_com_entrega(s, operador, armazem_id)
            historico = eventos.da_entidade(s, operador, 'armazem', armazem_id)

    acoes = cabecalho(
        'Credenciar armazém' if novo else a.nome,
        'Cadastro direto pelo backoffice. Critério de credenciamento ainda em definição (pendência 1.37).'
        if novo
        else f'{a.razao_social} · credenciado em {a.credenciado_em:%d/%m/%Y}',
        trilha=[('Armazéns', '/backoffice/armazens'), ('Credenciar' if novo else a.nome, None)],
    )
    if a:
        with acoes:
            selo(a.situacao)

    if a and a.situacao != S.ATIVO:
        aviso(f'{ROTULO[a.situacao]}: não aparece no formulário de registro', f'Motivo: {a.motivo_situacao or "—"}',
              tom='atencao')  # fmt: skip

    with bloco('Cadastro'):
        with ui.element('div').classes('grid grid-cols-1 sm:grid-cols-2 gap-4 w-full'):
            nome = ui.input('Nome (vai na CPR e na B3, até 35 caracteres)', value=a.nome if a else '').props(
                'outlined counter maxlength=35'
            )
            razao = ui.input('Razão social', value=a.razao_social if a else '').props('outlined')
            cnpj = ui.input('CNPJ', value=formatar_documento(a.cnpj) if a else '').props('outlined')
            regiao = ui.select(regioes, label='Região', value=a.regiao if a else None, with_input=True,
                               new_value_mode='add-unique').props('outlined')  # fmt: skip
            with ui.row().classes('w-full no-wrap gap-2'):
                cidade = ui.input('Município', value=a.cidade if a else '').props('outlined').classes('col')
                uf = ui.input('UF', value=a.uf if a else '').props('outlined maxlength=2').classes('w-20')
            capacidade = ui.number(
                'Capacidade declarada (sacas)', value=a.capacidade_sacas if a else None, min=0, precision=0
            ).props('outlined')
            desde = ui.input('Credenciado em', value=(a.credenciado_em if a else date.today()).isoformat()).props(
                'outlined type=date'
            )
        observacao = ui.textarea('Observação (documentos conferidos, seguro, contato)',
                                 value=(a.observacao if a else '') or '').props('outlined autogrow').classes('w-full')  # fmt: skip
        ui.label('Região nova: digite o nome e tecle Enter. Ela passa a aparecer no formulário de registro.').classes(
            'text-caption text-grey-7'
        )

        def dados() -> DadosArmazem:
            try:
                credenciado = date.fromisoformat(desde.value or '')
            except ValueError:
                credenciado = None
            return DadosArmazem(
                nome=nome.value or '', razao_social=razao.value or '', cnpj=cnpj.value or '',
                regiao=regiao.value or '', cidade=cidade.value or '', uf=uf.value or '',
                capacidade_sacas=int(capacidade.value) if capacidade.value is not None else None,
                observacao=observacao.value, credenciado_em=credenciado,
            )  # fmt: skip

        def salvar():
            salvo = {}

            def gravar():
                with sessao() as s:
                    feito = (armazens.credenciar(s, operador, dados()) if novo
                             else armazens.editar(s, operador, armazem_id, dados()))  # fmt: skip
                    salvo['id'] = feito.id

            if notificar_erros(gravar):
                ui.notify('Armazém credenciado.' if novo else 'Cadastro salvo.', type='positive')
                ui.navigate.to(f'/backoffice/armazens/{salvo["id"]}')

        with ui.row().classes('w-full justify-end gap-2'):
            botao('Voltar', lambda: ui.navigate.to('/backoffice/armazens'), tipo='texto')
            botao('Credenciar' if novo else 'Salvar', salvar, icone_nome='save')

    if novo:
        return

    with bloco('Situação'):
        if a.situacao == S.ATIVO:
            ui.label('Ativo: aparece no formulário de registro, na região dele.').classes('text-body2')
        with ui.row().classes('gap-2'):
            if a.situacao == S.ATIVO:
                ui.button('Suspender', icon='pause_circle',
                          on_click=lambda: _motivo(operador, a, 'Suspender', armazens.suspender,
                                                   'Some do formulário até ser reativado. Registros já assinados '
                                                   'não mudam; rascunhos com este armazém precisam escolher outro.'),
                          ).props('outline no-caps color=accent')  # fmt: skip
            else:
                ui.button('Reativar' if a.situacao == S.SUSPENSO else 'Credenciar de novo', icon='play_circle',
                          on_click=lambda: _reativar(operador, a)).props('outline no-caps')  # fmt: skip
            if a.situacao != S.DESCREDENCIADO:
                ui.button('Descredenciar', icon='block',
                          on_click=lambda: _motivo(operador, a, 'Descredenciar', armazens.descredenciar,
                                                   'Fim do credenciamento. Para voltar, é um credenciamento novo, '
                                                   'com nova data.'),
                          ).props('flat no-caps color=negative')  # fmt: skip

    with bloco(f'Registros com entrega aqui ({len(entregas)})'):
        if not entregas:
            ui.label('Nenhum registro escolheu este armazém ainda.').classes('text-body2 text-grey-7')
        for r in entregas:
            with (
                ui.row()
                .classes('w-full items-center gap-2 cursor-pointer')
                .on('click', lambda r=r: ui.navigate.to(f'/backoffice/registros/{r.id}'))
            ):
                ui.label(r.numero).classes('text-body2 text-weight-medium')
                ui.label(f'{formatar_inteiro(r.sacas or 0)} sacas · entrega {r.entrega_mes:02d}/{r.entrega_ano}'
                         if r.entrega_mes else '').classes('text-body2 text-grey-8')  # fmt: skip
                ui.space()
                selo_estado(r.estado, interno=True)

    with bloco('Histórico'), ui.column().classes('gap-3 w-full'):
        if not historico:
            vazio('Nenhuma alteração registrada desde a carga inicial.')
        for evento, quem in historico:
            with ui.row().classes('no-wrap items-start gap-3'):
                ui.icon('circle', size='10px', color='secondary').classes('q-mt-sm')
                with ui.column().classes('gap-0'):
                    ui.label(evento.descricao).classes('text-body2')
                    ui.label(f'{_hora(evento.momento)} · {quem or "Sistema"}').classes('text-caption text-grey-7')


def _motivo(operador: Usuario, a: Armazem, acao: str, fn, explicacao: str):
    with ui.dialog() as dialogo, ui.card().classes('w-full max-w-lg'):
        ui.label(f'{acao} {a.nome}').classes('text-h6')
        ui.label(explicacao).classes('text-body2')
        motivo = ui.textarea('Motivo').props('outlined autogrow').classes('w-full')

        def confirmar():
            def gravar():
                with sessao() as s:
                    fn(s, operador, a.id, motivo.value or '')

            if notificar_erros(gravar):
                dialogo.close()
                ui.navigate.reload()

        with ui.row().classes('w-full justify-end gap-2'):
            botao('Voltar', dialogo.close, tipo='texto')
            botao(acao, confirmar, tipo='perigo')
    dialogo.open()


def _reativar(operador: Usuario, a: Armazem):
    def gravar():
        with sessao() as s:
            armazens.reativar(s, operador, a.id)

    if notificar_erros(gravar):
        ui.navigate.reload()
