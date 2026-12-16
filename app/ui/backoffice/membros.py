"""Cadastro de membros pelo backoffice: o membro (PF ou PJ) e as pessoas que agem por ele."""

from nicegui import ui

from app.db import sessao
from app.domain.catalogos import ATUACOES
from app.domain.formatos import formatar_documento
from app.domain.models import Membro, Papel, TipoPessoa, Usuario
from app.services import membros
from app.services.erros import NaoEncontrado
from app.services.membros import TITULAR, DadosMembro, DadosPessoa
from app.ui.componentes import notificar_erros
from app.ui.tema import pagina, titulo_pagina

COLUNAS = [
    {'name': 'nome', 'label': 'Nome ou razão social', 'field': 'nome', 'align': 'left', 'sortable': True},
    {'name': 'documento', 'label': 'CPF/CNPJ', 'field': 'documento', 'align': 'left'},
    {'name': 'local', 'label': 'Cidade', 'field': 'local', 'align': 'left', 'sortable': True},
    {'name': 'pessoas', 'label': 'Pessoas', 'field': 'pessoas', 'align': 'left'},
    {'name': 'perfil', 'label': 'Perfil', 'field': 'perfil', 'align': 'left'},
    {'name': 'situacao', 'label': 'Situação', 'field': 'situacao', 'align': 'left', 'sortable': True},
]


def _situacao(m: Membro) -> str:
    if not m.ativo:
        return 'Desativado'
    if not m.signatarios():
        return 'Sem quem assine'
    if pendentes := m.termos_pendentes():
        return 'Termos pendentes: ' + ', '.join(v.usuario.nome.split()[0] for v in pendentes)
    return 'Ativo'


def _linha(m: Membro) -> dict:
    assinam = len(m.signatarios())
    operam = len(m.vinculos) - assinam
    pessoas = f'{assinam} assina{"m" if assinam != 1 else ""}' + (f', {operam} só opera' if operam else '')
    if m.tipo_pessoa == TipoPessoa.PF and len(m.vinculos) == 1:
        pessoas = m.vinculos[0].usuario.email
    return {
        'id': m.id,
        'nome': m.nome,
        'documento': formatar_documento(m.documento),
        'local': f'{m.cidade}/{m.uf}',
        'pessoas': pessoas,
        'perfil': ', '.join(ATUACOES[a] for a in m.atuacoes) + (' · PJ' if m.tipo_pessoa == TipoPessoa.PJ else ' · PF'),
        'situacao': _situacao(m),
    }


@pagina('/backoffice/membros', Papel.OPERADOR, 'Membros')
def tela_membros(operador: Usuario):
    with sessao() as s:
        linhas = [_linha(m) for m in membros.listar(s, operador)]

    with ui.row().classes('w-full items-end justify-between'):
        titulo_pagina(
            'Membros',
            'O membro é a parte do contrato (PF ou PJ). Numa empresa, todos os que assinam por ela assinam cada '
            'contrato e os termos do Clube.',
        )
        ui.button(
            'Cadastrar membro', icon='person_add', on_click=lambda: ui.navigate.to('/backoffice/membros/novo')
        ).props('unelevated no-caps')

    busca = ui.input(placeholder='Buscar por nome, documento, cidade ou e-mail').props('outlined dense clearable')
    busca.classes('w-full sm:w-96')
    tabela = ui.table(columns=COLUNAS, rows=linhas, row_key='id', pagination=20).classes('w-full cursor-pointer')
    tabela.props('flat bordered')
    tabela.bind_filter_from(busca, 'value')
    tabela.on('rowClick', lambda e: ui.navigate.to(f'/backoffice/membros/{e.args[1]["id"]}'))
    ui.label('Clique em um membro para ver e editar as pessoas.').classes('text-caption text-grey-7')


@pagina('/backoffice/membros/novo', Papel.OPERADOR, 'Cadastrar membro')
def novo_membro(operador: Usuario):
    formulario(operador, None)


@pagina('/backoffice/membros/{membro_id}', Papel.OPERADOR, 'Membro')
def editar_membro(operador: Usuario, membro_id: int):
    formulario(operador, membro_id)


def _pessoa(v=None, assina=True) -> dict:
    if v is None:
        return {'nome': '', 'cpf': '', 'email': '', 'funcao': '', 'assina': assina, 'existente': False, 'termos': None}
    return {
        'nome': v.usuario.nome,
        'cpf': formatar_documento(v.usuario.cpf or ''),
        'email': v.usuario.email,
        'funcao': v.funcao,
        'assina': v.assina,
        'existente': True,
        'termos': v.termos_aceitos_em,
    }


def formulario(operador: Usuario, membro_id: int | None):
    novo = membro_id is None
    m = None
    if not novo:
        try:
            with sessao() as s:
                m = membros.obter(s, operador, membro_id)
        except NaoEncontrado:
            titulo_pagina('Membro não encontrado')
            return

    pf = m is None or m.tipo_pessoa == TipoPessoa.PF
    titular = next((v for v in m.vinculos if v.funcao == TITULAR), None) if m else None
    # Na PF, o titular tem campo próprio (o e-mail); a lista guarda as outras pessoas, que só operam
    pessoas = [_pessoa(v) for v in (m.vinculos if m else []) if v is not titular]

    with ui.row().classes('w-full items-center gap-2'):
        ui.link('Membros', '/backoffice/membros').classes('text-primary')
        ui.label('›').classes('text-grey-6')
        ui.label('Novo' if novo else m.nome).classes('text-grey-8')
    titulo_pagina('Cadastrar membro' if novo else m.nome, None if novo else _situacao(m))

    with ui.card().classes('w-full'):
        tipo = ui.toggle(
            {TipoPessoa.PF: 'Pessoa física', TipoPessoa.PJ: 'Pessoa jurídica'},
            value=TipoPessoa.PF if pf else TipoPessoa.PJ,
        ).props('no-caps unelevated toggle-color=primary')
        with ui.element('div').classes('grid grid-cols-1 sm:grid-cols-2 gap-4 w-full'):
            documento = ui.input('CPF ou CNPJ', value=formatar_documento(m.documento) if m else '')
            nome = ui.input('Nome ou razão social', value=m.nome if m else '')
            cidade = ui.input('Cidade', value=m.cidade if m else '')
            uf = ui.input('UF', value=m.uf if m else '').props('maxlength=2')
            atuacoes = ui.select(ATUACOES, multiple=True, value=list(m.atuacoes) if m else [], label='Atuações'
                                 ).props('use-chips')  # fmt: skip

    with ui.card().classes('w-full'):
        ui.label('Habilitações').classes('text-subtitle1 text-weight-medium text-primary')
        ui.label('Só o backoffice liga e desliga. Cada mudança fica na auditoria.').classes('text-caption text-grey-7')
        pode_vender = ui.switch('Pode vender (ser o vendedor de um registro)', value=m.pode_vender if m else False)
        emite_cpr = ui.switch('Emite CPR (registro na B3). Só produtor ou cooperativa que pode vender',
                              value=m.emite_cpr if m else False)  # fmt: skip
        with ui.element('div').classes('grid grid-cols-1 sm:grid-cols-2 gap-4 w-full') as bloco_imovel:
            propriedade = ui.input('Imóvel de produção (vai na CPR)', value=(m.propriedade if m else '') or '')
            matricula = ui.input('Matrícula do imóvel', value=(m.matricula_imovel if m else '') or '')
        bloco_imovel.bind_visibility_from(emite_cpr, 'value')

    with ui.card().classes('w-full') as bloco_titular:
        ui.label('Acesso do titular').classes('text-subtitle1 text-weight-medium text-primary')
        ui.label('Na pessoa física, o titular assina com o próprio CPF (e-CPF).').classes('text-caption text-grey-7')
        email_titular = ui.input('E-mail', value=titular.usuario.email if titular else '').classes('w-full sm:w-96')
        if titular:
            email_titular.props('readonly').tooltip('O e-mail é da pessoa, que pode agir por outros membros.')
            ui.label('Termos aceitos' if titular.termos_aceitos_em else 'Termos ainda não aceitos').classes(
                'text-caption text-grey-7'
            )
    bloco_titular.bind_visibility_from(tipo, 'value', backward=lambda v: v == TipoPessoa.PF)

    with ui.card().classes('w-full gap-2'):
        with ui.row().classes('w-full items-center justify-between'):
            ui.label('Pessoas').classes('text-subtitle1 text-weight-medium text-primary')
            ui.button('Adicionar pessoa', icon='person_add', on_click=lambda: (pessoas.append(_pessoa(assina=not e_pf())),
                      lista.refresh())).props('flat no-caps color=primary')  # fmt: skip
        explicacao = ui.label().classes('text-caption text-grey-7')

        def e_pf() -> bool:
            return tipo.value == TipoPessoa.PF

        @ui.refreshable
        def lista():
            explicacao.text = (
                'Outras pessoas que operam pelo titular (criam e acompanham registros), sem assinar.'
                if e_pf()
                else 'Todos os que assinam pela empresa assinam cada contrato e os termos do Clube. Quem não assina '
                'só opera. A pessoa é a mesma em todas as empresas: o CPF já cadastrado é reaproveitado.'
            )
            if not pessoas:
                ui.label('Nenhuma pessoa.').classes('text-body2 text-grey-6')
            for p in pessoas:
                with ui.card().classes('w-full q-pa-sm').props('flat bordered'):
                    with ui.element('div').classes('grid grid-cols-1 sm:grid-cols-4 gap-x-4 gap-y-1 w-full'):
                        for campo, rotulo in (('nome', 'Nome'), ('cpf', 'CPF'), ('email', 'E-mail')):
                            entrada = ui.input(rotulo).bind_value(p, campo)
                            if p['existente']:
                                entrada.props('readonly')
                        ui.input('Função', placeholder='Sócio, diretor, procurador...').bind_value(p, 'funcao')
                    with ui.row().classes('w-full items-center'):
                        if e_pf():
                            p['assina'] = False
                            ui.label('Opera, não assina').classes('text-caption text-grey-7')
                        else:
                            ui.switch('Assina pela empresa').bind_value(p, 'assina')
                        if p['existente'] and p['assina']:
                            ui.label('· termos aceitos' if p['termos'] else '· termos pendentes').classes(
                                'text-caption text-grey-7'
                            )
                        ui.space()
                        ui.button(
                            'Remover', icon='delete', on_click=lambda p=p: (pessoas.remove(p), lista.refresh())
                        ).props('flat dense no-caps color=negative')

        lista()
        tipo.on_value_change(lambda: lista.refresh())

    def dados() -> DadosMembro:
        outras = [
            DadosPessoa(p['nome'] or '', p['cpf'] or '', p['email'] or '', p['funcao'] or '', bool(p['assina']))
            for p in pessoas
        ]
        if e_pf():
            nome_titular = titular.usuario.nome if titular else (nome.value or '')
            outras = [
                DadosPessoa(nome_titular, documento.value or '', email_titular.value or '', TITULAR, True),
                *outras,
            ]
        return DadosMembro(
            tipo_pessoa=tipo.value,
            documento=documento.value or '',
            nome=nome.value or '',
            cidade=cidade.value or '',
            uf=uf.value or '',
            propriedade=propriedade.value or None,
            matricula_imovel=matricula.value or None,
            atuacoes=list(atuacoes.value or []),
            pode_vender=pode_vender.value,
            emite_cpr=emite_cpr.value,
            pessoas=outras,
        )

    def salvar():
        salvo = {}

        def gravar():
            with sessao() as s:
                membro = (
                    membros.criar(s, operador, dados()) if novo else membros.editar(s, operador, membro_id, dados())
                )
                salvo['id'] = membro.id

        if notificar_erros(gravar):
            ui.notify('Membro salvo. Quem é novo recebeu o e-mail para criar a senha.', type='positive')
            ui.navigate.to(f'/backoffice/membros/{salvo["id"]}')

    def alternar_ativo():
        with sessao() as s:
            membros.alterar_ativo(s, operador, membro_id, not m.ativo)
        ui.navigate.reload()

    with ui.row().classes('w-full items-center'):
        if not novo:
            ui.button('Desativar membro' if m.ativo else 'Reativar membro', on_click=alternar_ativo).props(
                'flat no-caps color=negative' if m.ativo else 'flat no-caps'
            )
        ui.space()
        ui.button('Voltar', on_click=lambda: ui.navigate.to('/backoffice/membros')).props('flat no-caps')
        ui.button('Salvar', icon='save', on_click=salvar).props('unelevated no-caps')
