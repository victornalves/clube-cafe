"""Tema, cabeçalho e proteção de página. Tudo em ui/ é descartável; ver docs/plano-mvp.md."""

import inspect
from collections.abc import Callable
from contextlib import contextmanager

from fastapi.responses import RedirectResponse
from nicegui import app, ui

from app.db import sessao
from app.domain.models import Membro, Papel, TipoPessoa, Usuario
from app.services import adesao, auth, membros

# Reunião 5: "está pálido". Mesmos tons da logo, mais saturados, e cabeçalho verde sólido
CORES = {
    'primary': '#2F5A1E',  # verde da folha e do nome
    'secondary': '#6B3A17',  # marrom do grão
    'accent': '#B86B12',  # caramelo da folha
    'dark': '#24201B',
}
FUNDO = '#EFEADF'

MENU = {
    # Novo registro é a primeira aba e a página de entrada; a lista vem depois (reunião 5)
    Papel.MEMBRO: [('Novo registro', '/registros/novo'), ('Meus registros', '/'), ('Minha conta', '/conta')],
    Papel.OPERADOR: [
        ('Propostas', '/backoffice/propostas'),
        # Agrupados num menu, para a barra caber numa linha
        ('Cadastros', [('Membros', '/backoffice/membros'), ('Armazéns credenciados', '/backoffice/armazens')]),
        ('Registros', '/backoffice/registros'),
        ('Pendências', '/backoffice/pendencias'),
        ('Auditoria', '/backoffice/auditoria'),
        ('Simulador B3', '/backoffice/simulador-b3'),
    ],
}
INICIO = {Papel.MEMBRO: '/registros/novo', Papel.OPERADOR: '/backoffice/registros'}

ui.add_head_html(
    '<link rel="preconnect" href="https://fonts.googleapis.com">'
    '<link href="https://fonts.googleapis.com/css2?family=Cormorant+Garamond:wght@500;600&display=swap" rel="stylesheet">'
    f'<style>body {{ background: {FUNDO}; color: #24201B; }}'
    # Cartões destacados do fundo, títulos de seção com fio da cor da marca, cinzas mais escuros
    ' .q-card { box-shadow: 0 1px 3px rgba(36,32,27,.14), 0 1px 2px rgba(36,32,27,.08); border-radius: 8px; }'
    ' .text-grey-7 { color: #5A5248 !important; } .text-grey-8 { color: #443D34 !important; }'
    ' .q-header .marca { color: #fff; }'
    ' .simbolo-fundo { background: #fff; border-radius: 50%; padding: 3px; }'
    ' .q-stepper__tab--done .q-stepper__title, .q-stepper__tab--active .q-stepper__title { font-weight: 600; }'
    # Logotipo: nome em versalete serifado, como na logo da Câmara
    ' .marca { font-family: "Cormorant Garamond", serif; font-weight: 600; text-transform: uppercase;'
    ' letter-spacing: .1em; line-height: 1.15; color: #2F5A1E; }'
    # No celular o nome do cabeçalho quebra em duas linhas, para o ícone da conta caber ao lado
    ' .marca-cabecalho { font-size: 13px; letter-spacing: .06em; min-width: 0; }'
    ' .marca-destaque { font-size: 19px; text-align: center; text-wrap: balance; }'
    ' .marca-fio { height: 1px; width: 56px; background: #6B3A17; flex: none; }'
    ' @media print { .q-header, .nao-imprimir { display: none !important; } .q-page-container { padding-top: 0 !important; } }'
    ' @media (min-width: 600px) {'
    ' .marca-cabecalho { font-size: 17px; letter-spacing: .1em; white-space: nowrap; }'
    ' .marca-destaque { font-size: 25px; white-space: nowrap; } }'
    ' .q-stepper__step-inner { padding: 0 !important; }</style>',
    shared=True,
)


def usuario_logado() -> Usuario | None:
    usuario_id = app.storage.user.get('usuario_id')
    if usuario_id is None:
        return None
    with sessao() as s:
        usuario = auth.buscar(s, usuario_id)
    if usuario is not None:
        # Por quem a pessoa opera nesta sessão; membros.do_usuario confere o vínculo
        usuario.membro_ativo_id = app.storage.user.get('membro_id')
    return usuario


def pagina(rota: str, papel: Papel, titulo: str):
    """Página protegida. Sem login vai para /login; com o papel errado, para o início do próprio papel."""

    def decorador(conteudo: Callable[..., None]):
        def pagina_protegida(*args, **kwargs):
            usuario = usuario_logado()
            if usuario is None:
                return RedirectResponse('/login')
            if usuario.papel != papel:
                return RedirectResponse(INICIO[usuario.papel])
            # Membro aprovado assina os termos antes de qualquer outra tela (RN-114)
            if rota != '/termos':
                with sessao() as s:
                    if adesao.precisa_assinar_termos(s, usuario):
                        return RedirectResponse('/termos')
            with layout(usuario):
                conteudo(usuario, *args, **kwargs)

        # O FastAPI lê a assinatura para os parâmetros de rota; o usuário não é um deles
        assinatura = inspect.signature(conteudo)
        pagina_protegida.__signature__ = assinatura.replace(parameters=list(assinatura.parameters.values())[1:])
        pagina_protegida.__name__ = conteudo.__name__
        return ui.page(rota, title=f'{titulo} · {NOME}')(pagina_protegida)

    return decorador


NOME = 'Câmara do Comércio de Café'


def marca():
    """Logotipo do cabeçalho: símbolo e nome numa linha."""
    with ui.row().classes('items-center no-wrap gap-3 min-w-0'):
        ui.image('/static/simbolo.png').classes('w-10 h-10 flex-none simbolo-fundo')
        ui.label(NOME).classes('marca marca-cabecalho')


def marca_destaque():
    """Logotipo completo, como na logo: símbolo grande e o nome entre dois fios."""
    with ui.column().classes('items-center gap-4'):
        ui.image('/static/simbolo.png').classes('w-28 h-28')
        with ui.row().classes('items-center no-wrap gap-4'):
            ui.element('div').classes('marca-fio gt-xs')
            ui.label(NOME).classes('marca marca-destaque')
            ui.element('div').classes('marca-fio gt-xs')


def entrar_como(email: str, destino: str | None = None) -> bool:
    """Login de demonstração: troca de pessoa num clique (CLUBE_LOGIN_DEMO)."""
    with sessao() as s:
        usuario = auth.autenticar_demo(s, email)
    if usuario is None:
        ui.notify('Usuário de demonstração não encontrado. Rode scripts.seed ou scripts.demo.', type='warning')
        return False
    app.storage.user['usuario_id'] = usuario.id
    app.storage.user.pop('membro_id', None)
    ui.navigate.to(destino or INICIO[usuario.papel])
    return True


def operar_por(membro_id: int):
    """Troca o membro em nome de quem a pessoa opera (empresário de várias empresas)."""
    app.storage.user['membro_id'] = membro_id
    ui.navigate.to('/')


def _cargo(membro: Membro) -> str:
    if membro.tipo_pessoa == TipoPessoa.PJ:
        return membro.nome
    return 'corretor' if membro.corretor else 'membro'


def cargo(usuario: Usuario) -> tuple[str, list[tuple[int, str, bool]]]:
    """Como a pessoa aparece no cabeçalho (backoffice, corretor, a empresa por quem opera, ou membro) e, para quem
    age por mais de um membro, as opções de troca: (membro_id, rótulo, é o atual)."""
    if usuario.papel != Papel.MEMBRO:
        return 'backoffice', []
    with sessao() as s:
        atual = membros.vinculo_ativo(s, usuario)
        opcoes = [
            (v.membro_id, f'{v.membro.nome} · {v.funcao.lower()}{"" if v.assina else ", não assina"}', v.id == atual.id)
            for v in membros.vinculos_do_usuario(s, usuario)
        ]
        return _cargo(atual.membro), opcoes if len(opcoes) > 1 else []


def _itens(menu: list) -> list[tuple[str, str]]:
    """O menu sem grupos, para o celular."""
    return [
        item for rotulo, destino in menu for item in (destino if isinstance(destino, list) else [(rotulo, destino)])
    ]


def _menu_operar(opcoes: list[tuple[int, str, bool]]):
    with ui.menu():
        ui.menu_item('Operar por').props('disable')
        for membro_id, rotulo, atual in opcoes:
            with (
                ui.menu_item(on_click=lambda m=membro_id: operar_por(m)),
                ui.row().classes('items-center no-wrap gap-2'),
            ):
                ui.icon('check' if atual else 'none', size='xs').classes('text-primary')
                ui.label(rotulo).classes('text-weight-bold text-primary' if atual else '')


@contextmanager
def layout(usuario: Usuario):
    ui.colors(**CORES)
    backoffice = usuario.papel != Papel.MEMBRO
    como, opcoes = cargo(usuario)
    quem = f'{usuario.nome} ({como})'
    with ui.header().classes('bg-primary text-white shadow-2 q-px-md q-py-sm items-center no-wrap'):
        marca()
        if backoffice:
            ui.badge('Backoffice', color='accent').classes('q-ml-sm gt-xs')
        ui.space()
        with ui.row().classes('items-center gap-1 gt-xs no-wrap'):
            for rotulo, destino in MENU[usuario.papel]:
                if isinstance(destino, list):
                    with ui.button(rotulo).props('flat no-caps color=white icon-right=expand_more'), ui.menu():
                        for sub, d in destino:
                            ui.menu_item(sub, on_click=lambda d=d: ui.navigate.to(d))
                else:
                    ui.button(rotulo, on_click=lambda d=destino: ui.navigate.to(d)).props('flat no-caps color=white')
        texto = f'Olá, {usuario.nome.split()[0]} ({como})'
        # O menu do backoffice é largo: a saudação só cabe em tela grande; no resto, fica no menu da conta
        visivel = 'gt-md' if backoffice else 'gt-sm'
        if opcoes:
            # Quem age por mais de um membro troca por aqui
            with (
                ui.button(texto)
                .props('flat no-caps color=white dense icon-right=expand_more')
                .classes(f'text-body2 q-ml-md {visivel}')
                .style('max-width: 360px')
            ):
                _menu_operar(opcoes)
        else:
            saudacao = ui.label(texto)
            saudacao.classes(f'text-body2 text-white q-ml-md ellipsis {visivel}').style('max-width: 320px')
            saudacao.tooltip(quem)
        with ui.button(icon='account_circle').props('flat round color=white'), ui.menu():
            ui.menu_item(quem).props('disable')
            if opcoes:
                ui.separator()
                ui.menu_item('Operar por').props('disable')
                for membro_id, rotulo, atual in opcoes:
                    item = ui.menu_item(rotulo, on_click=lambda m=membro_id: operar_por(m))
                    if atual:
                        item.classes('text-weight-bold text-primary')
                ui.separator()
            for rotulo, destino in _itens(MENU[usuario.papel]):
                ui.menu_item(rotulo, on_click=lambda d=destino: ui.navigate.to(d)).classes('lt-sm')
            if auth.login_demo_ligado():
                ui.separator()
                ui.menu_item('Entrar como (demonstração)').props('disable')
                for email, nome, descricao in auth.PERSONAS_DEMO:
                    if email != usuario.email:
                        ui.menu_item(f'{nome} · {descricao}', on_click=lambda e=email: entrar_como(e))
                ui.separator()
            ui.menu_item('Sair', on_click=lambda: ui.navigate.to('/sair'))
    # Backoffice trabalha com tabelas largas; o membro, com leitura em coluna
    largura = 'max-w-7xl' if backoffice else 'max-w-5xl'
    with ui.column().classes(f'w-full {largura} mx-auto q-pa-md gap-4'):
        yield


@contextmanager
def layout_publico():
    """Páginas sem login: proposta de adesão, links recebidos por e-mail, caixa de e-mails simulada."""
    ui.colors(**CORES)
    with ui.header().classes('bg-primary text-white shadow-2 q-px-md q-py-sm items-center no-wrap'):
        with ui.link(target='/login').classes('no-underline'):
            marca()
        ui.space()
        ui.button('Entrar', on_click=lambda: ui.navigate.to('/login')).props('flat no-caps color=white')
    with ui.column().classes('w-full max-w-3xl mx-auto q-pa-md gap-4'):
        yield


def aviso_simulado(texto: str):
    with (
        ui.card().classes('w-full bg-orange-1 q-pa-sm').props('flat bordered'),
        ui.row().classes('no-wrap items-start gap-2'),
    ):
        ui.icon('science', color='secondary').classes('q-mt-xs')
        ui.label(texto).classes('text-body2 text-secondary')


def titulo_pagina(texto: str, subtitulo: str | None = None):
    with ui.column().classes('gap-0'):
        ui.label(texto).classes('text-h5 text-weight-medium')
        if subtitulo:
            ui.label(subtitulo).classes('text-body2 text-grey-8')
