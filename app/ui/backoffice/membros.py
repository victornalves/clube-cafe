"""Cadastro de membros pelo backoffice: o membro (PF ou PJ) e as pessoas que agem por ele."""

from collections import Counter

from nicegui import ui

from app.db import sessao
from app.domain.catalogos import ATUACOES
from app.domain.formatos import formatar_documento
from app.domain.models import Membro, Papel, PerfilVinculo, TipoPessoa, Usuario
from app.services import membros
from app.services.erros import NaoEncontrado
from app.services.membros import TITULAR, DadosMembro, DadosPessoa
from app.ui.componentes import aviso, bloco, botao, cabecalho, indicador, notificar_erros
from app.ui.tema import pagina

COLUNAS = [
    {'name': 'nome', 'label': 'Membro', 'field': 'nome', 'align': 'left', 'sortable': True},
    {'name': 'pessoas', 'label': 'Pessoas que agem por ele', 'field': 'pessoas', 'align': 'left'},
    {'name': 'habilitacoes', 'label': 'Habilitações', 'field': 'habilitacoes', 'align': 'left'},
    {'name': 'situacao', 'label': 'Situação', 'field': 'situacao', 'align': 'left', 'sortable': True},
]
PERFIS = {PerfilVinculo.ADMINISTRADOR: 'Administrador', PerfilVinculo.USUARIO: 'Usuário'}


def _situacao(m: Membro) -> str:
    if not m.ativo:
        return 'Desativado'
    if not m.signatarios():
        return 'Sem quem assine'
    if pendentes := m.termos_pendentes():
        return 'Termos pendentes: ' + ', '.join(v.usuario.nome.split()[0] for v in pendentes)
    return 'Ativo'


def _linha(m: Membro, empresas_da_pessoa: dict[int, int]) -> dict:
    return {
        'id': m.id,
        'nome': m.nome,
        'documento': formatar_documento(m.documento),
        'tipo': 'PJ' if m.tipo_pessoa == TipoPessoa.PJ else 'PF',
        'atuacoes': ', '.join(ATUACOES[a] for a in m.atuacoes),
        'local': f'{m.cidade}/{m.uf}',
        'pessoas': [
            {'nome': v.usuario.nome, 'assina': v.assina, 'admin': v.perfil == PerfilVinculo.ADMINISTRADOR,
             'outras': empresas_da_pessoa.get(v.usuario_id, 1) - 1}
            for v in m.vinculos
        ],
        'habilitacoes': ['Vende'] * m.pode_vender + ['Emite CPR'] * m.emite_cpr,
        'situacao': _situacao(m),
        # Para a busca achar pelas pessoas também
        'busca': ' '.join([m.nome, m.documento, m.cidade, *(f'{v.usuario.nome} {v.usuario.email}' for v in m.vinculos)]),
    }  # fmt: skip


SLOT_NOME = """
<q-td :props="props" style="font-family: var(--font-interface)">
  <div class="text-weight-bold">{{ props.row.nome }}</div>
  <div class="text-caption text-grey-8">{{ props.row.tipo }} · {{ props.row.documento }} · {{ props.row.local }}</div>
  <div class="text-caption text-grey-7">{{ props.row.atuacoes }}</div>
</q-td>"""
SLOT_PESSOAS = """
<q-td :props="props">
  <div v-for="p in props.value" class="row items-center no-wrap q-gutter-x-xs">
    <span>{{ p.nome }}</span>
    <q-icon v-if="p.assina" name="draw" size="16px" color="primary"><q-tooltip>Assina por este membro</q-tooltip></q-icon>
    <q-icon v-if="p.admin && props.row.tipo === 'PJ'" name="admin_panel_settings" size="16px" color="brown-6"><q-tooltip>Administrador</q-tooltip></q-icon>
    <span v-if="p.outras" class="text-caption text-grey-7">· também em {{ p.outras }} outra{{ p.outras > 1 ? 's' : '' }}</span>
  </div>
</q-td>"""
SLOT_HABILITACOES = """
<q-td :props="props">
  <span v-for="h in props.value" class="cc-chip q-mr-xs">{{ h }}</span>
  <span v-if="!props.value.length" class="text-grey-6">—</span>
</q-td>"""
SLOT_SITUACAO = """
<q-td :props="props">
  <span :class="'cc-selo ' + (props.value === 'Ativo' ? 'registrado' : props.value === 'Desativado' ? 'distratado' : 'aguardando')">
    {{ props.value.startsWith('Termos') ? 'Termos pendentes' : props.value }}</span>
  <q-tooltip v-if="props.value.startsWith('Termos')">{{ props.value }}</q-tooltip>
</q-td>"""


@pagina('/backoffice/membros', Papel.OPERADOR, 'Membros')
def tela_membros(operador: Usuario):
    with sessao() as s:
        todos = membros.listar(s, operador)
        empresas_da_pessoa = Counter(v.usuario_id for m in todos for v in m.vinculos)
        linhas = [_linha(m, empresas_da_pessoa) for m in todos]

    acoes = cabecalho(
        'Membros',
        'O membro é a parte do contrato: um produtor (PF) ou uma empresa (PJ). Quem entra no sistema e assina são as '
        'pessoas que agem por ele.',
    )
    with acoes:
        botao('Cadastrar membro', lambda: ui.navigate.to('/backoffice/membros/novo'), icone_nome='person_add')

    ativos = [m for m in todos if m.ativo]
    varias = sum(1 for n in empresas_da_pessoa.values() if n > 1)
    with ui.element('div').classes('cc-indicadores w-full'):
        indicador('Membros ativos', str(len(ativos)), f'{sum(m.tipo_pessoa == TipoPessoa.PJ for m in ativos)} empresas')
        indicador(
            'Podem vender', str(sum(m.pode_vender for m in ativos)), f'{sum(m.emite_cpr for m in ativos)} emitem CPR'
        )
        pendentes = sum(1 for m in ativos if m.termos_pendentes())
        indicador(
            'Termos pendentes', str(pendentes), 'membros com alguém sem aceitar', tom='atencao' if pendentes else ''
        )
        indicador('Pessoas em mais de um membro', str(varias), 'ver em Pessoas', link='/backoffice/pessoas')

    aviso(
        'Membro e pessoa',
        'A mesma pessoa (um CPF, um login, um e-CPF) pode agir por vários membros: o produtor que também é sócio de uma '
        'torrefadora, o procurador de duas fazendas. Ela troca de membro no topo da tela, sem novo cadastro.',
        tom='info',
    )

    busca = (
        ui.input(placeholder='Buscar por membro, documento, cidade, pessoa ou e-mail')
        .props('outlined dense clearable prepend-icon=search')
        .classes('w-full')
    )
    tabela = ui.table(columns=COLUNAS, rows=linhas, row_key='id', pagination=20).classes('w-full cursor-pointer')
    tabela.props('flat')
    tabela.add_slot('body-cell-nome', SLOT_NOME)
    tabela.add_slot('body-cell-pessoas', SLOT_PESSOAS)
    tabela.add_slot('body-cell-habilitacoes', SLOT_HABILITACOES)
    tabela.add_slot('body-cell-situacao', SLOT_SITUACAO)
    tabela.props(
        ':filter-method="(rows, termo) => rows.filter(r => r.busca.toLowerCase().includes(termo.toLowerCase()))"'
    )
    tabela.bind_filter_from(busca, 'value')
    tabela.on('rowClick', lambda e: ui.navigate.to(f'/backoffice/membros/{e.args[1]["id"]}'))


@pagina('/backoffice/membros/novo', Papel.OPERADOR, 'Cadastrar membro')
def novo_membro(operador: Usuario):
    formulario(operador, None)


@pagina('/backoffice/membros/{membro_id}', Papel.OPERADOR, 'Membro')
def editar_membro(operador: Usuario, membro_id: int):
    formulario(operador, membro_id)


def _pessoa(v=None, assina=True, outras: list[str] | None = None) -> dict:
    if v is None:
        return {'nome': '', 'cpf': '', 'email': '', 'funcao': '', 'assina': assina, 'existente': False, 'termos': None,
                'perfil': PerfilVinculo.USUARIO, 'outras': []}  # fmt: skip
    return {
        'nome': v.usuario.nome,
        'cpf': formatar_documento(v.usuario.cpf or ''),
        'email': v.usuario.email,
        'funcao': v.funcao,
        'assina': v.assina,
        'existente': True,
        'termos': v.termos_aceitos_em,
        'perfil': v.perfil,
        'outras': outras or [],
    }


def formulario(operador: Usuario, membro_id: int | None):
    novo = membro_id is None
    m = None
    outras: dict[int, list[str]] = {}
    if not novo:
        try:
            with sessao() as s:
                m = membros.obter(s, operador, membro_id)
                outras = membros.outras_empresas(s, operador, m)
        except NaoEncontrado:
            cabecalho('Membro não encontrado', trilha=[('Membros', '/backoffice/membros')])
            return

    pf = m is None or m.tipo_pessoa == TipoPessoa.PF
    titular = next((v for v in m.vinculos if v.funcao == TITULAR), None) if m else None
    # Na PF, o titular tem campo próprio (o e-mail); a lista guarda as outras pessoas, que só operam
    pessoas = [_pessoa(v, outras=outras.get(v.usuario_id)) for v in (m.vinculos if m else []) if v is not titular]

    cabecalho('Cadastrar membro' if novo else m.nome, None if novo else _situacao(m),
              trilha=[('Membros', '/backoffice/membros'), ('Novo' if novo else m.nome, None)])  # fmt: skip

    with bloco('Quem é o membro'):
        tipo = ui.toggle(
            {TipoPessoa.PF: 'Pessoa física', TipoPessoa.PJ: 'Pessoa jurídica'},
            value=TipoPessoa.PF if pf else TipoPessoa.PJ,
        ).props('no-caps unelevated toggle-color=primary')
        with ui.element('div').classes('grid grid-cols-1 sm:grid-cols-2 gap-4 w-full'):
            documento = ui.input('CPF ou CNPJ', value=formatar_documento(m.documento) if m else '').props('outlined')
            nome = ui.input('Nome ou razão social', value=m.nome if m else '').props('outlined')
            cidade = ui.input('Cidade', value=m.cidade if m else '').props('outlined')
            uf = ui.input('UF', value=m.uf if m else '').props('outlined maxlength=2')
            atuacoes = ui.select(ATUACOES, multiple=True, value=list(m.atuacoes) if m else [], label='Atuações'
                                 ).props('outlined use-chips')  # fmt: skip

    with bloco('Habilitações', subtitulo='Só o backoffice liga e desliga. Cada mudança fica na auditoria.'):
        pode_vender = ui.switch('Pode vender (ser o vendedor de um registro)', value=m.pode_vender if m else False)
        emite_cpr = ui.switch('Emite CPR (registro na B3). Só produtor ou cooperativa que pode vender',
                              value=m.emite_cpr if m else False)  # fmt: skip
        with ui.element('div').classes('grid grid-cols-1 sm:grid-cols-2 gap-4 w-full') as bloco_imovel:
            propriedade = ui.input('Imóvel de produção (vai na CPR)', value=(m.propriedade if m else '') or '').props(
                'outlined'
            )
            matricula = ui.input('Matrícula do imóvel', value=(m.matricula_imovel if m else '') or '').props('outlined')
        bloco_imovel.bind_visibility_from(emite_cpr, 'value')

    with bloco(
        'Acesso do titular', subtitulo='Na pessoa física, o titular assina com o próprio CPF (e-CPF).'
    ) as bloco_titular:
        email_titular = ui.input('E-mail', value=titular.usuario.email if titular else '').props('outlined')
        email_titular.classes('w-full sm:w-96')
        if titular:
            email_titular.props('readonly').tooltip('O e-mail é da pessoa, que pode agir por outros membros.')
            ui.label('Termos aceitos' if titular.termos_aceitos_em else 'Termos ainda não aceitos').classes(
                'text-caption text-grey-7'
            )
            if outras.get(titular.usuario_id):
                ui.label('Também age por: ' + ', '.join(outras[titular.usuario_id])).classes('text-caption text-grey-8')
    bloco_titular.bind_visibility_from(tipo, 'value', backward=lambda v: v == TipoPessoa.PF)

    with bloco('Pessoas que agem pelo membro'):
        botao('Adicionar pessoa', lambda: (pessoas.append(_pessoa(assina=not e_pf())), lista.refresh()),
              tipo='secundario', icone_nome='person_add', compacto=True)  # fmt: skip
        explicacao = ui.label().classes('text-caption text-grey-7')

        def e_pf() -> bool:
            return tipo.value == TipoPessoa.PF

        @ui.refreshable
        def lista():
            explicacao.text = (
                'Outras pessoas que operam pelo titular (criam e acompanham registros), sem assinar.'
                if e_pf()
                else 'Todos os que assinam pela empresa assinam cada contrato e os termos do Clube. Quem não assina '
                'só opera. O administrador vê as pessoas da empresa e pede inclusões e saídas; o backoffice aprova. A '
                'pessoa é a mesma em todas as empresas: o CPF já cadastrado é reaproveitado.'
            )
            if not pessoas:
                ui.label('Nenhuma pessoa.').classes('text-body2 text-grey-6')
            for p in pessoas:
                with ui.element('div').classes('cc-pessoa-cartao w-full'):
                    with ui.element('div').classes('grid grid-cols-1 sm:grid-cols-4 gap-x-4 gap-y-2 w-full'):
                        for campo_nome, rotulo in (('nome', 'Nome'), ('cpf', 'CPF'), ('email', 'E-mail')):
                            entrada = ui.input(rotulo).props('outlined dense').bind_value(p, campo_nome)
                            if p['existente']:
                                entrada.props('readonly')
                        ui.input('Função', placeholder='Sócio, diretor, procurador...').props(
                            'outlined dense'
                        ).bind_value(p, 'funcao')
                    if p['outras']:
                        ui.label('Também age por: ' + ', '.join(p['outras'])).classes('text-caption text-grey-8')
                    with ui.row().classes('w-full items-center gap-4'):
                        if e_pf():
                            p['assina'] = False
                            ui.label('Opera, não assina').classes('text-caption text-grey-7')
                        else:
                            ui.switch('Assina pela empresa').bind_value(p, 'assina')
                            ui.select(PERFIS, label='Perfil').props('outlined dense options-dense').classes(
                                'w-40'
                            ).bind_value(p, 'perfil')
                        if p['existente']:
                            ui.label('· termos aceitos' if p['termos'] else '· termos pendentes').classes(
                                'text-caption text-grey-7'
                            )
                        ui.space()
                        botao('Remover', lambda p=p: (pessoas.remove(p), lista.refresh()), tipo='perigo-texto',
                              icone_nome='delete', compacto=True)  # fmt: skip

        lista()
        tipo.on_value_change(lambda: lista.refresh())

    def dados() -> DadosMembro:
        outras = [
            DadosPessoa(
                p['nome'] or '',
                p['cpf'] or '',
                p['email'] or '',
                p['funcao'] or '',
                bool(p['assina']),
                PerfilVinculo(p['perfil']),
            )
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

    with ui.row().classes('w-full items-center gap-2'):
        if not novo:
            botao('Desativar membro' if m.ativo else 'Reativar membro', alternar_ativo,
                  tipo='perigo-texto' if m.ativo else 'texto')  # fmt: skip
        ui.space()
        botao('Voltar', lambda: ui.navigate.to('/backoffice/membros'), tipo='texto')
        botao('Salvar', salvar, icone_nome='save')
