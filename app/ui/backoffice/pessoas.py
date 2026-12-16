"""Pessoas (I): quem tem acesso ao Clube e por quais membros opera. Membro é a parte do contrato (pessoa física ou
empresa); pessoa é quem entra no sistema e assina. A mesma pessoa pode agir por várias empresas."""

from html import escape

from nicegui import ui

from app.db import sessao
from app.domain.formatos import formatar_documento
from app.domain.models import Papel, PerfilVinculo, Usuario
from app.services import acessos
from app.ui.componentes import aviso, cabecalho
from app.ui.tema import pagina


@pagina('/backoffice/pessoas', Papel.OPERADOR, 'Pessoas')
def tela_pessoas(operador: Usuario):
    with sessao() as s:
        linhas = []
        for u in acessos.pessoas(s, operador):
            empresas = [
                f'<a href="/backoffice/membros/{v.membro_id}" class="cc-chip {"verde" if v.assina else ""}" '
                f'style="text-decoration:none">{escape(v.membro.nome)} · {escape(v.funcao)}'
                f'{" · admin" if v.perfil == PerfilVinculo.ADMINISTRADOR else ""}</a>'
                for v in u.vinculos
            ]
            linhas.append({
                'id': u.id, 'nome': u.nome, 'cpf': formatar_documento(u.cpf or ''), 'email': u.email,
                'empresas': ' '.join(empresas) or '—', 'n': len(u.vinculos),
                'busca': ' '.join([u.nome, u.cpf or '', u.email, *(v.membro.nome for v in u.vinculos)]),
                'certificado': (f'{u.certificado_tipo} · até {u.certificado_validade:%m/%Y}'
                                if u.certificado_validade else 'Sem e-CPF'),
                'acesso': (u.ultimo_acesso_em.astimezone().strftime('%d/%m/%Y %H:%M') if u.ultimo_acesso_em
                           else ('Nunca entrou' if u.senha_hash else 'Convite pendente')),
            })  # fmt: skip
    varias = sum(1 for linha in linhas if linha['n'] > 1)
    cabecalho('Pessoas', 'Quem entra no Clube e assina. A parte do contrato é o membro (pessoa física ou empresa); '
              'uma pessoa pode agir por vários membros.')  # fmt: skip
    aviso(None, f'{len(linhas)} pessoas · {varias} agem por mais de um membro. Em verde, os vínculos em que a pessoa '
          'assina os contratos. Para incluir ou tirar alguém de um membro, edite o membro ou aprove um pedido de '
          'acesso.', 'info', 'groups')  # fmt: skip
    colunas = [
        {'name': 'nome', 'label': 'Nome', 'field': 'nome', 'align': 'left', 'sortable': True},
        {'name': 'cpf', 'label': 'CPF', 'field': 'cpf', 'align': 'left'},
        {'name': 'empresas', 'label': 'Age por', 'field': 'empresas', 'align': 'left'},
        {'name': 'certificado', 'label': 'e-CPF', 'field': 'certificado', 'align': 'left'},
        {'name': 'acesso', 'label': 'Último acesso', 'field': 'acesso', 'align': 'left'},
    ]
    busca = (
        ui.input(placeholder='Buscar por nome, CPF, e-mail ou membro')
        .props('outlined dense clearable')
        .classes('w-full sm:w-96')
    )
    tabela = ui.table(columns=colunas, rows=linhas, row_key='id', pagination=50).props('flat').classes('w-full')
    tabela.add_slot(
        'body-cell-empresas',
        """
        <q-td :props="props"><div style="display:flex; flex-wrap:wrap; gap:4px; white-space:normal"
        v-html="props.value"></div></q-td>""",
    )
    tabela.props(
        ':filter-method="(rows, termo) => rows.filter(r => r.busca.toLowerCase().includes(termo.toLowerCase()))"'
    )
    tabela.bind_filter_from(busca, 'value')
