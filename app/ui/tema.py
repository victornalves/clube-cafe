"""Tema, esqueleto de tela e proteção de página.

Esqueleto do styleguide (artefato Design System, 15/12/2026): barra verde com a marca e a conta, menu lateral com
grupos à esquerda, conteúdo ao lado. Membro e backoffice usam o mesmo esqueleto; muda só a lista de destinos. No
celular, o membro navega pela barra inferior; o backoffice abre o menu numa gaveta.
"""

import inspect
from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import dataclass
from html import escape

from fastapi.responses import RedirectResponse
from nicegui import app, context, ui

from app.db import sessao
from app.domain.models import Membro, Papel, TipoPessoa, Usuario
from app.services import adesao, auth, membros

NOME = 'Clube do Café'
DESCRICAO = 'Registro de contratos de café entre membros'

# Para os componentes do Quasar; o resto vem dos tokens (static/css/tokens.css)
CORES = {
    'primary': '#2F5A1E',  # verde
    'secondary': '#6B3A17',  # marrom
    'accent': '#B86B12',  # caramelo
    'dark': '#24201B',  # tinta
    'negative': '#A3281B',  # erro
    'positive': '#2F5A1E',
    'info': '#2B5470',
    'warning': '#8A4E0B',
}


@dataclass(frozen=True)
class Destino:
    rotulo: str
    rota: str
    icone: str
    contador: str | None = None  # nome de uma função em CONTADORES
    curto: str | None = None  # rótulo na navegação inferior do celular


# Grupos do menu lateral: (título do grupo, destinos). Título vazio = sem cabeçalho de grupo
MENU: dict[Papel, list[tuple[str, list[Destino]]]] = {
    Papel.MEMBRO: [
        ('', [Destino('Início', '/', 'home', 'membro_pendencias', 'Início')]),
        (
            'Registros',
            [
                Destino('Novo registro', '/registros/novo', 'add_circle', curto='Novo'),
                Destino('Meus registros', '/registros', 'description', curto='Registros'),
            ],
        ),
        (
            'Conta',
            [
                Destino('Notificações', '/notificacoes', 'notifications', 'membro_notificacoes'),
                Destino('Minha conta', '/conta', 'person', curto='Conta'),
            ],
        ),
    ],
    Papel.OPERADOR: [
        ('', [Destino('Painel', '/backoffice', 'space_dashboard')]),
        (
            'Trabalho do dia',
            [
                Destino('Pendências', '/backoffice/pendencias', 'pending_actions', 'bo_pendencias'),
                Destino('Propostas', '/backoffice/propostas', 'how_to_reg', 'bo_propostas'),
                Destino('Acessos', '/backoffice/acessos', 'manage_accounts', 'bo_acessos'),
            ],
        ),
        (
            'Operação',
            [
                Destino('Registros', '/backoffice/registros', 'description'),
                Destino('Membros', '/backoffice/membros', 'groups'),
                Destino('Pessoas', '/backoffice/pessoas', 'badge'),
                Destino('Armazéns', '/backoffice/armazens', 'warehouse'),
            ],
        ),
        (
            'Controle',
            [
                Destino('Avisos aos membros', '/backoffice/avisos', 'campaign'),
                Destino('Auditoria', '/backoffice/auditoria', 'fact_check'),
                Destino('Configurações', '/backoffice/configuracoes', 'tune'),
            ],
        ),
    ],
}
RODAPE = {
    Papel.MEMBRO: [Destino('Termos do Clube', '/termos-do-clube', 'gavel')],
    Papel.OPERADOR: [Destino('Simulador da B3', '/backoffice/simulador-b3', 'science')],
}
INICIO = {Papel.MEMBRO: '/', Papel.OPERADOR: '/backoffice'}


def _contadores() -> dict[str, Callable]:
    from app.services import inicio, painel

    return {
        'membro_pendencias': inicio.contador,
        'membro_notificacoes': inicio.avisos_nao_lidos,
        'bo_pendencias': painel.contar_pendencias,
        'bo_propostas': painel.contar_propostas,
        'bo_acessos': painel.contar_acessos,
    }


ui.add_head_html(
    '<link rel="preconnect" href="https://fonts.googleapis.com">'
    '<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>'
    '<link href="https://fonts.googleapis.com/css2?family=Cormorant+Garamond:wght@500;600'
    '&family=IBM+Plex+Mono:wght@400;500&family=Source+Sans+3:wght@400;600;700&display=swap" rel="stylesheet">'
    '<link rel="stylesheet" href="/static/css/tokens.css">'
    '<link rel="stylesheet" href="/static/css/componentes.css">'
    '<link rel="stylesheet" href="/static/css/quasar.css">',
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


def pagina(rota: str, papel: Papel, titulo: str, ativo: str | None = None, anonimo: Callable[[], None] | None = None):
    """Página protegida. Sem login vai para /login (ou mostra `anonimo`, a landing no /); com o papel errado, para o
    início do próprio papel. `ativo` é a rota do item do menu que fica marcado (o detalhe de um registro marca a lista)."""

    def decorador(conteudo: Callable[..., None]):
        def pagina_protegida(*args, **kwargs):
            usuario = usuario_logado()
            if usuario is None:
                if anonimo is not None:
                    return anonimo()
                return RedirectResponse('/login')
            if usuario.papel != papel:
                return RedirectResponse(INICIO[usuario.papel])
            # Membro aprovado assina os termos antes de qualquer outra tela (RN-114)
            if rota != '/termos':
                with sessao() as s:
                    if adesao.precisa_assinar_termos(s, usuario):
                        return RedirectResponse('/termos')
            with layout(usuario, ativo or rota):
                conteudo(usuario, *args, **kwargs)

        # O FastAPI lê a assinatura para os parâmetros de rota; o usuário não é um deles
        assinatura = inspect.signature(conteudo)
        pagina_protegida.__signature__ = assinatura.replace(parameters=list(assinatura.parameters.values())[1:])
        pagina_protegida.__name__ = conteudo.__name__
        return ui.page(rota, title=f'{titulo} · {NOME}')(pagina_protegida)

    return decorador


def marca(destino: str = '/'):
    """Símbolo sobre disco claro e o nome em versalete, numa linha (componente Marca)."""
    ui.html(
        f'<a class="cc-marca" href="{destino}" aria-label="{NOME}, início">'
        f'<img src="/static/simbolo.png" alt=""><span>{NOME}</span></a>'
    )


def marca_destaque():
    """Símbolo grande, o nome em display e a descrição embaixo: login e adesão."""
    with ui.column().classes('items-center gap-3'):
        ui.image('/static/simbolo.png').classes('w-24 h-24')
        ui.html(f'<h1 class="cc-display" style="text-align:center">{NOME}</h1>')
        ui.label(DESCRICAO).classes('text-body1 text-grey-8 text-center')


def entrar(usuario: Usuario, destino: str | None = None):
    """Abre a sessão e guarda o acesso (o Início mostra o anterior)."""
    with sessao() as s:
        u = s.get(Usuario, usuario.id)
        auth.registrar_acesso(s, u)
    app.storage.user['usuario_id'] = usuario.id
    app.storage.user.pop('membro_id', None)
    ui.navigate.to(destino or INICIO[usuario.papel])


def entrar_como(email: str, destino: str | None = None) -> bool:
    """Login de demonstração: troca de pessoa num clique (CLUBE_LOGIN_DEMO)."""
    with sessao() as s:
        usuario = auth.autenticar_demo(s, email)
    if usuario is None:
        ui.notify('Usuário de demonstração não encontrado. Rode scripts.seed ou scripts.demo.', type='warning')
        return False
    entrar(usuario, destino)
    return True


def operar_por(membro_id: int):
    """Troca o membro em nome de quem a pessoa opera (quem age por várias empresas)."""
    app.storage.user['membro_id'] = membro_id
    ui.navigate.to('/')


def _cargo(membro: Membro) -> str:
    if membro.tipo_pessoa == TipoPessoa.PJ:
        return membro.nome
    return 'corretor' if membro.corretor else 'membro'


def cargo(usuario: Usuario) -> tuple[str, list[tuple[int, str, bool]]]:
    """Como a pessoa aparece na conta (backoffice, corretor, a empresa por quem opera, ou membro) e, para quem age
    por mais de um membro, as opções de troca: (membro_id, rótulo, é o atual)."""
    if usuario.papel != Papel.MEMBRO:
        return 'Backoffice', []
    with sessao() as s:
        atual = membros.vinculo_ativo(s, usuario)
        opcoes = [
            (v.membro_id, f'{v.membro.nome} · {v.funcao.lower()}{"" if v.assina else ", não assina"}', v.id == atual.id)
            for v in membros.vinculos_do_usuario(s, usuario)
        ]
        return _cargo(atual.membro), opcoes if len(opcoes) > 1 else []


def _iniciais(nome: str) -> str:
    partes = nome.split()
    return (partes[0][0] + (partes[-1][0] if len(partes) > 1 else '')).upper()


def _contar(usuario: Usuario, nome: str | None) -> int:
    if not nome:
        return 0
    try:
        with sessao() as s:
            return _contadores()[nome](s, usuario)
    except Exception:  # noqa: BLE001 — contador nunca derruba a página
        return 0


def _item_menu(d: Destino, ativo: str, numero: int, discreto: bool = False):
    atual = ativo == d.rota
    with ui.link(target=d.rota).classes(f'cc-menu-item{" discreto" if discreto else ""}') as item:
        ui.icon(d.icone)
        ui.label(d.rotulo)
        if numero:
            ui.html(f'<span class="cc-contador{" atencao" if d.contador == "membro_notificacoes" else ""}">'
                    f'{numero}</span>')  # fmt: skip
    if atual:
        item.props('aria-current=page')


def _conta(usuario: Usuario, como: str, opcoes: list[tuple[int, str, bool]]):
    with ui.button().props('flat no-caps').classes('q-pa-none') as botao, ui.element('div').classes('cc-conta'):
        ui.html(f'<span class="cc-avatar" aria-hidden="true">{_iniciais(usuario.nome)}</span>')
        ui.html(f'<span class="gt-xs" style="text-align:left">{escape(usuario.nome.split()[0])}'
                f'<small>{escape(como)}</small></span>')  # fmt: skip
        ui.icon('expand_more').classes('gt-xs')
    botao.props(f'aria-label="Conta de {usuario.nome}"')
    with botao, ui.menu().props('anchor="bottom right" self="top right"'):
        ui.menu_item(f'{usuario.nome} · {como}').props('disable')
        if opcoes:
            ui.separator()
            ui.menu_item('Operar por').props('disable')
            for membro_id, rotulo, atual in opcoes:
                item = ui.menu_item(rotulo, on_click=lambda m=membro_id: operar_por(m))
                if atual:
                    item.classes('text-weight-bold text-primary')
        if usuario.papel == Papel.MEMBRO:
            ui.separator()
            ui.menu_item('Minha conta', on_click=lambda: ui.navigate.to('/conta'))
        if auth.login_demo_ligado():
            ui.separator()
            ui.menu_item('Entrar como (demonstração)').props('disable')
            for email, nome, descricao in auth.PERSONAS_DEMO:
                if email != usuario.email:
                    ui.menu_item(f'{nome} · {descricao}', on_click=lambda e=email: entrar_como(e))
        ui.separator()
        ui.menu_item('Sair', on_click=lambda: ui.navigate.to('/sair'))


@contextmanager
def layout(usuario: Usuario, ativo: str = ''):
    ui.colors(**CORES)
    membro = usuario.papel == Papel.MEMBRO
    como, opcoes = cargo(usuario)
    grupos = MENU[usuario.papel]
    numeros = {d.rota: _contar(usuario, d.contador) for _, destinos in grupos for d in destinos}

    gaveta = ui.left_drawer(value=None, fixed=True, bordered=True).classes('cc-gaveta q-pa-none')
    gaveta.props('width=256 breakpoint=1023')
    with gaveta, ui.element('nav').classes('cc-menu-lateral').props('aria-label="Menu principal"'):
        for titulo, destinos in grupos:
            if titulo:
                ui.html(f'<div class="cc-menu-grupo">{titulo}</div>')
            for d in destinos:
                _item_menu(d, ativo, numeros.get(d.rota, 0))
        with ui.element('div').classes('cc-menu-rodape'):
            for d in RODAPE[usuario.papel]:
                _item_menu(d, ativo, 0, discreto=True)

    with ui.header().classes('cc-barra items-center no-wrap'):
        # Menu: no backoffice abaixo de 1024px; no membro só entre 600 e 1024 (no celular, a navegação inferior)
        botao_menu = ui.button(icon='menu', on_click=gaveta.toggle).props('flat round aria-label="Abrir o menu"')
        botao_menu.classes('lt-md' + (' gt-xs' if membro else ''))
        marca(INICIO[usuario.papel])
        if not membro:
            ui.html('<span class="cc-etiqueta-ambiente gt-xs">Backoffice</span>')
        ui.space()
        _conta(usuario, como, opcoes)

    if membro:
        with ui.footer().classes('cc-nav-inferior lt-sm').props('role=navigation aria-label="Navegação"'):
            for _, destinos in grupos:
                for d in destinos:
                    if not d.curto:
                        continue
                    numero = numeros.get(d.rota, 0)
                    ponto = '<span class="cc-ponto"></span>' if numero else ''
                    corrente = ' aria-current="page"' if ativo == d.rota else ''
                    ui.html(f'<a href="{d.rota}"{corrente}><i class="q-icon notranslate material-icons">{d.icone}'
                            f'{ponto}</i>{d.curto}</a>').classes('contents')  # fmt: skip

    largura = 'cc-conteudo-membro' if membro else 'cc-conteudo-backoffice'
    with ui.element('main').classes('cc-conteudo'), ui.element('div').classes(largura):
        yield


@contextmanager
def layout_publico(larga: bool = False):
    """Páginas sem login: adesão, links recebidos por e-mail, caixa de e-mails simulada."""
    ui.colors(**CORES)
    with ui.header().classes('cc-barra items-center no-wrap'):
        marca('/')
        ui.space()
        ui.button('Entrar', icon='login', on_click=lambda: ui.navigate.to('/login')).props('flat no-caps color=white')
    with ui.element('main').classes(f'cc-pagina-publica{" larga" if larga else ""}'):
        yield


def aviso_simulado(texto: str):
    """Aviso de ambiente simulado (marrom), como no componente Aviso."""
    with ui.element('div').classes('cc-aviso simulado w-full'):
        ui.icon('science')
        ui.label(texto).classes('texto')


def titulo_pagina(texto: str, subtitulo: str | None = None):
    """Cabeçalho simples: título em serifa e a frase de apoio. Para trilha e ações, use componentes.cabecalho."""
    with ui.element('div').classes('cc-cabecalho'), ui.element('div'):
        ui.html(f'<h1>{escape(texto)}</h1>')
        if subtitulo:
            ui.label(subtitulo).classes('cc-subtitulo')


def rota_atual() -> str:
    try:
        return context.client.page.path
    except Exception:  # noqa: BLE001
        return ''
