"""Caixa de e-mails simulada, como uma caixa de entrada: a lista à esquerda e a mensagem aberta à direita.

A mensagem aparece no modelo que sairia de verdade (app/templates/email.html, ou whatsapp.html para o código por
WhatsApp). O botão da mensagem passa por /emails/{id}/abrir: se o destinatário é uma persona de demonstração e o link
pede login, entra como ela antes de seguir. Tudo só existe com o login de demonstração ligado.
"""

from datetime import datetime
from html import escape
from urllib.parse import urlencode

from fastapi import Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from nicegui import app, ui

from app.db import sessao
from app.domain.models import EmailSimulado, Usuario
from app.services import auth, emails
from app.services.erros import AcessoNegado, NaoEncontrado
from app.ui.tema import layout_publico, titulo_pagina

# Destinos que pedem login: com destinatário persona, a caixa entra como ele antes de abrir
PROTEGIDOS = ('/registros', '/conta', '/notificacoes', '/backoffice', '/termos')
REMETENTE = 'Clube do Café <nao-responda@clube.demo>'


def _quando(momento: datetime) -> str:
    local = momento.astimezone()
    hoje = datetime.now().astimezone().date()
    if local.date() == hoje:
        return f'{local:%H:%M}'
    if local.year == hoje.year:
        return f'{local:%d/%m}'
    return f'{local:%d/%m/%Y}'


def _iniciais(nome: str) -> str:
    partes = [p for p in (nome or '?').split() if p[0].isalpha()]
    return (partes[0][0] + (partes[-1][0] if len(partes) > 1 else '')).upper() if partes else '?'


def _pede_login(email: EmailSimulado) -> bool:
    link = email.link or ''
    return bool(email.registro_id) or link == '/' or link.startswith(PROTEGIDOS)


def _passa(e: EmailSimulado, filtro: dict) -> bool:
    termo = (filtro['q'] or '').strip().lower()
    texto = f'{e.assunto} {e.para_nome} {e.para_email} {e.corpo}'.lower()
    return (
        (not filtro['para'] or e.para_email == filtro['para'])
        and (not filtro['tipo'] or e.tipo == filtro['tipo'])
        and (not termo or termo in texto)
    )


def _consulta(filtro: dict) -> str:
    feitos = {k: v for k, v in filtro.items() if v}
    return f'?{urlencode(feitos)}' if feitos else ''


@ui.page('/emails', title='E-mails simulados · Clube do Café')
def caixa_de_entrada(para: str = '', tipo: str = '', q: str = ''):
    tela(None, {'para': para, 'tipo': tipo, 'q': q})


@ui.page('/emails/{email_id}', title='E-mail simulado · Clube do Café')
def mensagem(email_id: int, para: str = '', tipo: str = '', q: str = ''):
    tela(email_id, {'para': para, 'tipo': tipo, 'q': q})


def tela(email_id: int | None, filtro: dict):
    with layout_publico(larga=True):
        try:
            with sessao() as s:
                lista = emails.caixa(s)
                aberto = emails.obter(s, email_id) if email_id else None
        except AcessoNegado:
            titulo_pagina('Página não encontrada')
            return
        except NaoEncontrado:
            titulo_pagina('E-mail não encontrado', 'Ele pode ter sido apagado ao refazer a demonstração.')
            ui.link('Voltar para a caixa de entrada', '/emails')
            return

        with ui.row().classes('w-full items-end justify-between no-wrap cc-caixa-topo'):
            titulo_pagina('Caixa de e-mails (simulada)',
                          'Tudo o que o sistema mandaria por e-mail ou WhatsApp, mais recente primeiro. Abra uma '
                          'mensagem e use o botão dela para seguir como o destinatário.')  # fmt: skip
            ui.button('Atualizar', icon='refresh', on_click=ui.navigate.reload).props('flat no-caps')

        with ui.element('div').classes('cc-caixa' + (' com-mensagem' if aberto else '')):
            with ui.element('section').classes('cc-caixa-lista').props('aria-label="Mensagens"'):
                _lista(lista, aberto, filtro)
            with ui.element('section').classes('cc-caixa-leitura').props('aria-label="Mensagem aberta"'):
                if aberto:
                    _leitura(aberto, filtro)
                else:
                    with ui.element('div').classes('cc-caixa-vazia'):
                        ui.icon('mark_email_unread', size='48px')
                        ui.label('Escolha uma mensagem para ler.')


def _lista(lista: list[EmailSimulado], aberto: EmailSimulado | None, filtro: dict):
    destinatarios = {e.para_email: e.para_nome for e in reversed(lista)}
    presentes = {e.tipo for e in lista}
    tipos = {t.value: rotulo for t, rotulo in emails.ROTULO_TIPO.items() if t in presentes}

    with ui.element('div').classes('cc-caixa-filtros'):
        busca = (
            ui.input(placeholder='Buscar assunto, nome ou texto', value=filtro['q'])
            .props('outlined dense clearable debounce=300')
            .classes('w-full')
        )
        busca.props('prepend-icon=search')
        with ui.row().classes('w-full no-wrap gap-2'):
            sel_para = ui.select({'': 'Todos', **destinatarios}, value=filtro['para'] if filtro['para'] in destinatarios
                                 else '', label='Para').props('outlined dense options-dense').classes('col')  # fmt: skip
            sel_tipo = ui.select({'': 'Todos', **tipos}, value=filtro['tipo'] if filtro['tipo'] in tipos else '',
                                 label='Tipo').props('outlined dense options-dense').classes('col')  # fmt: skip

    @ui.refreshable
    def itens():
        atual = {'para': sel_para.value or '', 'tipo': sel_tipo.value or '', 'q': busca.value or ''}
        filtrados = [e for e in lista if _passa(e, atual)]
        ui.label(f'{len(filtrados)} de {len(lista)} mensagens').classes('cc-caixa-contagem')
        if not filtrados:
            ui.label('Nenhuma mensagem com esses filtros.').classes('cc-caixa-contagem')
        consulta = _consulta(atual)
        partes = []
        for e in filtrados:
            ativo = ' ativo' if aberto and e.id == aberto.id else ''
            canal = '<span class="canal whatsapp">WhatsApp</span>' if e.canal == 'whatsapp' else ''
            partes.append(
                f'<a class="cc-caixa-item{ativo}" href="/emails/{e.id}{consulta}"'
                f'{' aria-current="true"' if ativo else ""}>'
                f'<span class="avatar" aria-hidden="true">{escape(_iniciais(e.para_nome))}</span>'
                f'<span class="corpo"><span class="linha1"><span class="para">{escape(e.para_nome)}</span>'
                f'<span class="hora">{_quando(e.criado_em)}</span></span>'
                f'<span class="assunto">{escape(e.assunto)}</span>'
                f'<span class="linha3"><span class="tipo">{escape(emails.ROTULO_TIPO.get(e.tipo, ""))}</span>'
                f'{canal}</span></span></a>'
            )
        ui.html(''.join(partes)).classes('w-full')

    with ui.element('div').classes('cc-caixa-itens'):
        itens()
    for campo in (busca, sel_para, sel_tipo):
        campo.on_value_change(itens.refresh)


def _leitura(email: EmailSimulado, filtro: dict):
    whatsapp = email.canal == 'whatsapp'
    with ui.element('div').classes('cc-caixa-cabecalho'):
        ui.link('← Caixa de entrada', f'/emails{_consulta(filtro)}').classes('cc-caixa-voltar')
        ui.html(f'<h2>{escape(email.assunto)}</h2>')
        with ui.row().classes('items-center gap-2'):
            ui.html(f'<span class="cc-chip">{escape(emails.ROTULO_TIPO.get(email.tipo, ""))}</span>')
            if whatsapp:
                ui.html('<span class="cc-chip caramelo">WhatsApp (simulado)</span>')
        remetente = 'Clube do Café (conta comercial no WhatsApp)' if whatsapp else REMETENTE
        destino = emails.destino_whatsapp(email) if whatsapp else email.para_email
        momento = email.criado_em.astimezone()
        # Num só bloco: cada ui.html vem dentro de um div, o que desmontaria a grade de rótulo e valor
        ui.html(
            '<dl class="cc-caixa-meta">'
            f'<dt>De</dt><dd>{escape(remetente)}</dd>'
            f'<dt>Para</dt><dd>{escape(email.para_nome)} &lt;{escape(destino)}&gt;</dd>'
            f'<dt>Data</dt><dd>{momento:%d/%m/%Y, às %H:%M}</dd></dl>'
        )
        if email.link and _pede_login(email) and email.para_email in {p for p, _, _ in auth.PERSONAS_DEMO}:
            ui.label(f'O botão da mensagem entra como {email.para_nome.split()[0]} (login de demonstração).').classes(
                'cc-caixa-dica'
            )
    ui.element('iframe').classes('cc-caixa-quadro').props(
        f'src="/emails/{email.id}/conteudo" title="Conteúdo da mensagem" loading="lazy"'
    )


@app.get('/emails/{email_id}/conteudo')
def conteudo(email_id: int, request: Request):
    """O HTML da mensagem, aberto no quadro da caixa (como um cliente de e-mail mostraria)."""
    try:
        with sessao() as s:
            email = emails.obter(s, email_id)
            html = emails.renderizar(email, str(request.base_url), cta_url=f'/emails/{email_id}/abrir', base_imagens='')
    except (AcessoNegado, NaoEncontrado):
        return Response('Mensagem não encontrada.', status_code=404)
    return HTMLResponse(html, headers={'Cache-Control': 'no-store'})


@ui.page('/emails/{email_id}/abrir')
def abrir(email_id: int):
    """O botão da mensagem. Para persona de demonstração com destino que pede login, entra como ela antes."""
    try:
        with sessao() as s:
            email = emails.obter(s, email_id)
            link = email.link
            if link and _pede_login(email):
                usuario: Usuario | None = auth.autenticar_demo(s, email.para_email)
                if usuario is not None:
                    auth.registrar_acesso(s, usuario)
                    app.storage.user['usuario_id'] = usuario.id
                    app.storage.user.pop('membro_id', None)
    except (AcessoNegado, NaoEncontrado):
        return RedirectResponse('/emails')
    return RedirectResponse(link or f'/emails/{email_id}')
