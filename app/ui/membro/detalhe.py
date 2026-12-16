"""Telas 08, 09 e 10 juntas: envelope, assinatura simulada e detalhe com linha do tempo."""

from datetime import UTC, datetime

from fastapi import Response
from fastapi.responses import RedirectResponse
from nicegui import app, ui

from app.db import sessao
from app.domain.estados import Estado
from app.domain.models import (
    Assinatura,
    Envelope,
    PapelNoRegistro,
    Registro,
    SituacaoEnvelope,
    TipoDocumento,
    TipoPessoa,
    Usuario,
)
from app.services import documentos, envelopes, membros, registros, visualizacao
from app.services.erros import NaoEncontrado
from app.ui.componentes import bloco, detalhes_registro, notificar_erros, selo_estado, visualizar
from app.ui.membro.liquidacao import COM_REGISTRO
from app.ui.membro.liquidacao import painel as painel_liquidacao
from app.ui.membro.pedidos import blocos as blocos_pedidos
from app.ui.tema import titulo_pagina, usuario_logado

PAPEL = {
    PapelNoRegistro.VENDEDOR: 'Vendedor (emitente)',
    PapelNoRegistro.COMPRADOR: 'Comprador (credor)',
    PapelNoRegistro.CORRETOR: 'Corretor (interveniente)',
}
NOME_DOCUMENTO = {TipoDocumento.CONTRATO: 'Contrato', TipoDocumento.CPR: 'CPR'}


@app.get('/documentos/{documento_id}')
def baixar_documento(documento_id: int, baixar: int = 0):
    usuario = usuario_logado()
    if usuario is None:
        return RedirectResponse('/login')
    try:
        with sessao() as s:
            documento, nome = documentos.obter_pdf(s, usuario, documento_id)
    except NaoEncontrado:
        return Response('Documento não encontrado.', status_code=404)
    return Response(
        documento.pdf, media_type='application/pdf',
        headers={'Content-Disposition': f'{"attachment" if baixar else "inline"}; filename="{nome}"'},
    )  # fmt: skip


@app.get('/documentos/{documento_id}/pagina/{n}')
def pagina_documento(documento_id: int, n: int):
    """Uma página do documento como imagem, para ver na tela sem baixar."""
    usuario = usuario_logado()
    if usuario is None:
        return Response(status_code=401)
    try:
        with sessao() as s:
            documento, _ = documentos.obter_pdf(s, usuario, documento_id)
            imagens = visualizacao.paginas(documento.pdf)
    except NaoEncontrado:
        return Response('Documento não encontrado.', status_code=404)
    if not 1 <= n <= len(imagens):
        return Response('Página não encontrada.', status_code=404)
    return Response(imagens[n - 1], media_type='image/png', headers={'Cache-Control': 'private, max-age=3600'})


def ver_documento(usuario: Usuario, documento_id: int, titulo: str):
    with sessao() as s:
        documento, _ = documentos.obter_pdf(s, usuario, documento_id)
        total = visualizacao.numero_de_paginas(documento.pdf)
    visualizar(titulo, [f'/documentos/{documento_id}/pagina/{i}' for i in range(1, total + 1)],
               f'/documentos/{documento_id}?baixar=1')  # fmt: skip


def hora(momento: datetime) -> str:
    return momento.astimezone().strftime('%d/%m/%Y, às %H:%M')


def _assinatura_label(a: Assinatura) -> str:
    docs = ' e '.join(NOME_DOCUMENTO[t] for t in a.documentos)
    pela = f' pela {a.membro.nome}' if a.membro.tipo_pessoa == TipoPessoa.PJ else ''
    return f'{a.nome_assinante}{pela} · {PAPEL[a.papel]} · assina {docs}'


def documentos_envelope(envelope: Envelope, usuario: Usuario | None = None):
    with ui.row().classes('gap-2'):
        for d in envelope.documentos:
            nome = 'Contrato' if d.tipo == TipoDocumento.CONTRATO else 'CPR'
            ui.button(
                f'Ver {nome.lower()}',
                icon='visibility',
                on_click=lambda d=d, nome=nome: visualizar(
                    f'/documentos/{d.id}', f'{nome} · envelope {envelope.versao}'
                ),
            ).props('outline no-caps color=secondary')


def assinaturas_envelope(envelope: Envelope):
    for a in envelope.assinaturas:
        with ui.row().classes('w-full items-center no-wrap gap-2'):
            if a.assinado_em:
                ui.icon('check_circle', color='primary')
            else:
                ui.icon('radio_button_unchecked', color='grey-6')
            with ui.column().classes('gap-0'):
                ui.label(_assinatura_label(a)).classes('text-body2')
                if a.assinado_em:
                    ui.label(f'Assinou em {hora(a.assinado_em)}').classes('text-caption text-grey-7')
                else:
                    ui.label('Assinatura pendente').classes('text-caption text-grey-7')


def _contagem(envelope: Envelope):
    rotulo = ui.label().classes('text-subtitle1 text-weight-medium text-accent')

    def atualizar():
        restante = int((envelope.expira_em - datetime.now(UTC)).total_seconds())
        if restante <= 0:
            rotulo.text = 'A janela de assinatura terminou.'
            return
        horas, resto = divmod(restante, 3600)
        relogio = f'{horas}:{resto // 60:02d}:{resto % 60:02d}' if horas else f'{resto // 60:02d}:{resto % 60:02d}'
        rotulo.text = f'Faltam {relogio} para a janela de assinatura fechar'

    atualizar()
    ui.timer(1, atualizar)


def _acao(usuario: Usuario, registro: Registro, fn, sucesso: str):
    def executar():
        with sessao() as s:
            fn(s, usuario, registro.id)

    if notificar_erros(executar):
        ui.notify(sucesso, type='positive')
        ui.navigate.reload()


def _painel_envelope(usuario: Usuario, registro: Registro, eu_id: int):
    envelope = envelopes.atual(registro)
    autor = registro.autor_id == usuario.id

    if registro.estado == Estado.AGUARDANDO_ASSINATURAS:
        minha = envelopes.minha_pendente(envelope, eu_id, usuario.id)
        assino = any(a.membro_id == eu_id and a.usuario_id == usuario.id for a in envelope.assinaturas)
        with bloco('Envelope para assinatura'):
            _contagem(envelope)
            ui.label(
                ('Contrato e CPR vão juntos num envelope só. ' if registro.com_cpr else '')
                + 'Cada parte assina na própria conta, dentro da janela.'
            ).classes('text-body2 text-grey-8')
            documentos_envelope(envelope)
            ui.separator()
            assinaturas_envelope(envelope)
            with ui.row().classes('w-full items-center q-mt-sm'):
                if autor and not any(a.assinado_em for a in envelope.assinaturas):
                    ui.button(
                        'Cancelar envelope',
                        on_click=lambda: _acao(usuario, registro, envelopes.cancelar_envelope, 'Envelope cancelado.'),
                    ).props('flat no-caps color=negative')
                ui.space()
                if minha:
                    ui.button(
                        'Revisar e assinar',
                        icon='draw',
                        on_click=lambda: ui.navigate.to(f'/registros/{registro.id}/assinar'),
                    ).props('unelevated no-caps size=lg')
                elif assino:
                    ui.label('Sua parte está feita. Aguardando as outras assinaturas.').classes('text-grey-8')
                else:
                    ui.label('Você opera por este membro, mas não assina. Aguardando as assinaturas.').classes(
                        'text-grey-8'
                    )

    elif registro.estado == Estado.JANELA_EXPIRADA:
        with bloco('A janela de assinatura terminou'):
            ui.label('Nem todas as partes assinaram a tempo.').classes('text-body1')
            assinaturas_envelope(envelope)
            if autor:
                ui.label(
                    'Reabrir gera o envelope de novo, com nova janela, e todas as partes assinam outra vez.'
                ).classes('text-body2 text-grey-8')
                with ui.row().classes('w-full justify-end'):
                    ui.button(
                        'Cancelar registro',
                        on_click=lambda: _acao(usuario, registro, envelopes.cancelar_expirado, 'Registro cancelado.'),
                    ).props('flat no-caps color=negative')
                    ui.button(
                        'Reabrir janela',
                        icon='refresh',
                        on_click=lambda: _acao(usuario, registro, envelopes.reabrir_janela, 'Janela reaberta.'),
                    ).props('unelevated no-caps')
            else:
                ui.label('Quem criou o registro decide se reabre a janela ou cancela.').classes('text-grey-8')

    elif registro.estado in COM_REGISTRO:
        with bloco('Registrado na B3' if registro.com_cpr else 'Registrado no Clube'):
            with ui.row().classes('items-center gap-2'):
                ui.icon('verified', color='primary', size='md')
                ui.label(f'Registrado em {hora(registro.registrado_em)}').classes('text-subtitle1')
            if registro.com_cpr:
                ui.label(f'Número de controle na B3: {registro.numero_controle_b3}').classes('text-body1')
            documentos_envelope(envelope)
            assinaturas_envelope(envelope)

    elif registro.estado == Estado.CANCELADO:
        with bloco('Registro cancelado'):
            ui.label('Este registro foi cancelado. A linha do tempo mostra quando e por quê.')

    elif envelope is not None and envelope.situacao == SituacaoEnvelope.CONCLUIDO:
        # Assinado, enviando, falha ou correção: para o membro, tudo é "Assinado"
        with bloco('Envelope assinado'):
            ui.label(
                'Contrato assinado por todas as partes. O registro na B3 está em processamento; '
                'você não precisa fazer nada.'
            )
            assinaturas_envelope(envelope)
            documentos_envelope(envelope)


def _linha_do_tempo(usuario: Usuario, registro: Registro):
    with sessao() as s:
        linha = envelopes.linha_do_tempo(s, usuario, registro.id)
    with bloco('Linha do tempo'), ui.column().classes('gap-3 w-full'):
        for evento in linha:
            with ui.row().classes('no-wrap items-start gap-3'):
                ui.icon('circle', size='10px', color='primary').classes('q-mt-sm')
                with ui.column().classes('gap-0'):
                    ui.label(evento.descricao).classes('text-body2')
                    ui.label(hora(evento.momento)).classes('text-caption text-grey-7')


def _retrato(registro: Registro) -> tuple:
    """O que, mudando em outra tela (assinatura, pagamento, aceite), pede para recarregar esta."""
    env = envelopes.atual(registro)
    pedido = registro.pedido_aberto()
    return (registro.estado, env.versao if env else 0, len(env.pendentes()) if env else 0,
            len(registro.pagamentos), len(registro.aceites), len(registro.ocorrencias),
            registro.ocorrencia_aberta() is None, len(registro.pedidos), pedido.situacao if pedido else None,
            len(pedido.envelope.pendentes()) if pedido and pedido.envelope else 0)  # fmt: skip


def detalhe(usuario: Usuario, registro: Registro):
    with sessao() as s:
        vinculo = membros.vinculo_ativo(s, usuario)
    eu = vinculo.membro
    retrato = _retrato(registro)

    with ui.row().classes('w-full items-center gap-2'):
        ui.link('Meus registros', '/registros').classes('text-primary')
        ui.label('›').classes('text-grey-6')
        ui.label(registro.numero).classes('text-grey-8')
    with ui.row().classes('w-full items-center justify-between'):
        titulo_pagina(f'Contrato {registro.numero}', f'{registro.vendedor.nome} → {registro.comprador.nome}')
        selo_estado(registro.estado, texto=envelopes.situacao_para_o_membro(registro, eu.id, usuario.id))

    _painel_envelope(usuario, registro, eu.id)
    if registro.estado in COM_REGISTRO:
        painel_liquidacao(usuario, registro, vinculo)
        blocos_pedidos(usuario, registro, vinculo)
    _linha_do_tempo(usuario, registro)
    detalhes_registro(registro)

    def acompanhar():
        """As outras partes assinam em outras telas: recarrega quando o envelope muda."""
        with sessao() as s:
            try:
                atual = registros.obter(s, usuario, registro.id)
            except NaoEncontrado:
                return
            agora = _retrato(atual)
        if agora != retrato:
            ui.navigate.reload()

    ui.timer(3, acompanhar)
