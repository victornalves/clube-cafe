"""Telas públicas da adesão: 02 (propor), 02b (enviada), 02c (assinar por link), diligência, criar senha e caixa simulada."""

from fastapi import Response
from fastapi.responses import RedirectResponse
from nicegui import app, events, ui

from app.db import sessao
from app.domain import adesao as dominio
from app.domain.adesao import SituacaoProposta
from app.domain.models import PropostaAdesao
from app.services import adesao, auth, emails
from app.services.adesao import (
    DOCUMENTOS_ACEITE,
    VERSAO_TERMOS,
    Arquivo,
)
from app.services.erros import AcessoNegado, ErroDeNegocio, NaoEncontrado
from app.ui.componentes import bloco, notificar_erros
from app.ui.tema import INICIO, aviso_simulado, entrar_como, layout_publico, titulo_pagina

# Textos simulados; os definitivos vêm do escritório (Vinícius, reunião 5)
TEXTOS_ACEITE = {
    'Termos de uso': [
        'O membro usa a plataforma para formalizar, assinar e registrar contratos de café com outros membros.',
        ('Toda transação registrada está sujeita às regras do Clube do Café e às do Agente de Registro na B3.'),
        'Alterações destes termos são comunicadas por circular, pela plataforma e por e-mail.',
    ],
    'Política de privacidade (LGPD)': [
        (
            'Os dados pessoais informados servem para a análise da proposta, a identificação nos contratos e o registro na '
            'B3, com base na execução de contrato e no cumprimento de obrigação legal (Lei 13.709/2018, art. 7º, II e V).'
        ),
        'Os membros podem consultar, pelo nome, quem é membro do Clube, para escolher a outra parte de um contrato.',
        (
            'O titular pode pedir acesso, correção e informação sobre o compartilhamento dos seus dados pelo canal da '
            'Clube.'
        ),
    ],
    'Estatuto do Clube': [
        'O Clube é um ambiente fechado de negociação entre membros admitidos pelo comitê de admissão.',
        (
            'A admissão é discricionária: o comitê pode recusar uma proposta sem apresentar motivo, e o candidato '
            'reconhece que a recusa não gera direito a indenização.'
        ),
        'Litígios entre membros vão à arbitragem e classificação do Clube, fora da plataforma.',
    ],
    'Regimento dos comitês': [
        'O comitê de admissão se reúne periodicamente e decide sobre as propostas de adesão.',
        'Os comitês de arbitragem e de classificação atuam nos litígios entre membros e na avaliação de amostras.',
    ],
    'Contratos-padrão e padrões de qualidade': [
        'Os registros usam o contrato de compra e venda a termo e a CPR de liquidação física padrão do Clube.',
        'A qualidade do café segue os padrões de classificação publicados pelo Clube.',
    ],
}
ACEITOS = '.pdf,.jpg,.jpeg,.png'
DEZ_MB = 10 * 1024 * 1024


def _hora(momento) -> str:
    return momento.astimezone().strftime('%d/%m/%Y, às %H:%M')


def _upload(rotulo: str, ao_receber, multiplo: bool = False):
    async def receber(e: events.UploadEventArguments):
        ao_receber(Arquivo(e.file.name, e.file.content_type, await e.file.read()))

    ui.upload(
        label=rotulo, auto_upload=True, multiple=multiplo, max_file_size=DEZ_MB, on_upload=receber,
        on_rejected=lambda: ui.notify('Arquivo acima de 10 MB.', type='warning'),
    ).props(f'accept={ACEITOS} flat bordered color=grey-2 text-color=primary').classes('w-full')  # fmt: skip


def _secao(titulo: str, subtitulo: str | None = None):
    return bloco(titulo, subtitulo=subtitulo)


@ui.page('/adesao', title='Propor adesão · Clube do Café')
def propor():
    from app.ui.publico.assistente_adesao import assistente

    with layout_publico():
        conteudo = ui.column().classes('w-full gap-4')
    assistente(conteudo, enviada)


def _textos_dos_termos():
    for doc in DOCUMENTOS_ACEITE:
        ui.label(f'{doc} · versão {VERSAO_TERMOS}').classes('text-subtitle2 text-primary q-mt-sm')
        for i, paragrafo in enumerate(TEXTOS_ACEITE[doc], start=1):
            ui.label(f'{i}. {paragrafo}').classes('text-body2')


@ui.page('/termos-da-camara')
def termos_endereco_antigo():
    return RedirectResponse('/termos-do-clube')


@ui.page('/termos-do-clube', title='Termos do Clube · Clube do Café')
def termos_do_clube():
    with layout_publico():
        titulo_pagina('Termos do Clube', 'O que o candidato aceita ao propor adesão.')
        aviso_simulado('Textos simulados. As versões definitivas vêm do escritório jurídico.')
        with ui.card().classes('w-full'):
            _textos_dos_termos()


def _resumo(proposta: PropostaAdesao) -> dict:
    return {
        'numero': proposta.numero,
        'nome': proposta.nome,
        'corretor': proposta.corretor_nome,
        'signatarios': [(dominio.rotulo_papel(s.papel, s.funcao), s.nome) for s in proposta.signatarios],
    }


def enviada(p: dict):
    """Tela 02b."""
    with ui.row().classes('items-center gap-2'):
        ui.icon('mark_email_read', size='lg', color='primary')
        titulo_pagina('Proposta enviada para assinatura', f'Número de acompanhamento: {p["numero"]}')
    with _secao('Assinaturas da proposta'):
        for papel, nome in p['signatarios']:
            with ui.row().classes('items-center gap-2'):
                ui.icon('radio_button_unchecked', color='grey-6')
                ui.label(f'{nome} · {papel} · aguardando').classes('text-body2')
    with _secao('O que acontece agora'):
        if p['corretor']:
            ui.label(f'{p["nome"]} recebe a proposta preenchida por {p["corretor"]} e assina pelo próprio link. '
                     'O corretor não assina por ele.')  # fmt: skip
        ui.label('Cada pessoa recebe um link por e-mail para assinar. Se um proponente recusar ou deixar o prazo '
                 'passar, a proposta não segue e o candidato pode refazê-la.')  # fmt: skip
        ui.label('Com todas as assinaturas, a proposta entra na fila do comitê de admissão, que se reúne uma vez '
                 'por semana e pode aprovar, recusar ou pedir mais dados.')  # fmt: skip
    if auth.login_demo_ligado():
        aviso_simulado('Demonstração: nenhum e-mail sai de verdade. Os links de assinatura estão na caixa de '
                       'e-mails simulada.')  # fmt: skip
        ui.button('Abrir a caixa de e-mails simulada', icon='inbox', on_click=lambda: ui.navigate.to('/emails')).props(
            'unelevated no-caps'
        )


@ui.page('/adesao/assinar/{token}', title='Assinar proposta · Clube do Café')
def assinar(token: str):
    """Tela 02c: candidato ou proponente, membro do Clube ou não, pelo link do e-mail."""
    with layout_publico():
        try:
            with sessao() as s:
                sig = adesao.abrir_para_assinar(s, token)
                proposta = sig.proposta
                # Na PF, o candidato já aparece na linha de cima; na PJ, os outros que assinam pela empresa entram
                outros = [x for x in proposta.signatarios if x.id != sig.id and (x.papel != 'candidato' or x.funcao)]
                carta = next((a for a in proposta.anexos if a.signatario_id == sig.id), None)
                documentos = [a for a in proposta.anexos if a.tipo == 'documento']
        except NaoEncontrado:
            titulo_pagina('Link inválido', 'Confira se o endereço está completo.')
            return

        titulo_pagina(
            f'Assine a proposta de adesão · {proposta.numero}',
            f'{sig.nome}, você assina {dominio.como(sig.papel, sig.funcao)}.',
        )
        with _secao('O que você está assinando'):
            ui.label(f'Candidato: {proposta.nome} · {proposta.cidade}/{proposta.uf}')
            for x in outros:
                ui.label(f'{dominio.rotulo_papel(x.papel, x.funcao)}: {x.nome}').classes('text-body2')
            if proposta.corretor_nome:
                ui.label(f'Preenchida por {proposta.corretor_nome}, corretor.').classes('text-body2 text-grey-8')
            if carta:
                ui.link(f'Sua carta de recomendação: {carta.nome_arquivo}', f'/adesao/anexo/{token}/{carta.id}',
                        new_tab=True)  # fmt: skip
            for doc in documentos:
                ui.link(f'Documento: {doc.nome_arquivo}', f'/adesao/anexo/{token}/{doc.id}', new_tab=True)
            ui.label(f'Este link vale até {_hora(proposta.assinaturas_vencem_em)}.').classes('text-caption text-grey-7')

        if sig.assinado_em or sig.recusado_em:
            feito = 'assinou' if sig.assinado_em else 'recusou'
            with _secao('Você já respondeu'):
                ui.label(f'Você {feito} esta proposta em {_hora(sig.assinado_em or sig.recusado_em)}.')
            return
        if proposta.situacao != SituacaoProposta.AGUARDANDO_ASSINATURAS:
            with _secao('Esta proposta não recebe mais assinaturas'):
                ui.label(f'Situação: {dominio.ROTULO[SituacaoProposta(proposta.situacao)]}.')
            return

        with _secao('Confirmar e assinar'):
            texto = ('Confirmo os dados da proposta da empresa e assino por ela.' if sig.funcao
                     else 'Confirmo os dados da minha proposta e assino por minha conta.' if sig.papel == 'candidato'
                     else 'Li a minha carta de recomendação, confirmo que conheço o candidato e assino por minha conta.')  # fmt: skip
            confirmo = ui.checkbox(texto)
            if sig.papel == 'candidato':
                # Quem assina pelo candidato aceita os termos aqui; no primeiro acesso, não assina de novo (reunião 5)
                with ui.row().classes('items-center no-wrap gap-1'):
                    termos = ui.checkbox(f'Li e aceito os documentos do Clube: {"; ".join(DOCUMENTOS_ACEITE)}.')
                    ui.link('ler', '/termos-do-clube', new_tab=True).classes('text-caption')
            else:
                termos = None
            aviso_simulado('Assinatura simulada. Na versão final, este passo abre o aplicativo do seu certificado '
                           'digital (token, nuvem ou arquivo A1).')  # fmt: skip

            def agir(fn, mensagem):
                def executar():
                    with sessao() as s:
                        fn(s, token)

                if notificar_erros(executar):
                    ui.notify(mensagem, type='positive')
                    ui.navigate.reload()

            with ui.row().classes('w-full justify-between'):
                ui.button(
                    'Recusar assinar', on_click=lambda: agir(adesao.recusar_assinatura, 'Recusa registrada.')
                ).props('flat no-caps color=negative')
                botao = ui.button('Assinar (simulado)', icon='draw',
                                  on_click=lambda: agir(adesao.assinar, 'Assinatura registrada.'))  # fmt: skip
                botao.props('unelevated no-caps')
                prontos = [c for c in (confirmo, termos) if c is not None]
                botao.set_enabled(False)
                for c in prontos:
                    c.on_value_change(lambda: botao.set_enabled(all(x.value for x in prontos)))


@ui.page('/adesao/diligencia/{token}', title='Responder ao comitê · Clube do Café')
def diligencia(token: str):
    with layout_publico():
        try:
            with sessao() as s:
                proposta = adesao.abrir_diligencia(s, token)
        except NaoEncontrado:
            titulo_pagina('Link inválido')
            return
        titulo_pagina(f'O comitê pediu mais informações · {proposta.numero}', proposta.nome)
        with _secao('O que o comitê pediu'):
            ui.label(proposta.diligencia_pedido)
        if proposta.situacao != SituacaoProposta.EM_DILIGENCIA:
            with _secao('Pedido já respondido'):
                ui.label(proposta.diligencia_resposta or 'Resposta enviada com anexos.')
            return
        arquivos: list[Arquivo] = []
        with _secao('Sua resposta'):
            resposta = ui.textarea('Resposta').props('outlined autogrow').classes('w-full')
            anexados = ui.label().classes('text-caption text-grey-7')

            def guardar(arquivo: Arquivo):
                arquivos.append(arquivo)
                anexados.text = 'Anexados: ' + ', '.join(a.nome for a in arquivos)

            _upload('Documentos (opcional)', guardar, multiplo=True)

            def enviar():
                def gravar():
                    with sessao() as s:
                        adesao.responder_diligencia(s, token, resposta.value, arquivos)

                if notificar_erros(gravar):
                    ui.notify('Resposta enviada ao comitê.', type='positive')
                    ui.navigate.reload()

            with ui.row().classes('w-full justify-end'):
                ui.button('Enviar resposta', icon='send', on_click=enviar).props('unelevated no-caps')


@ui.page('/acesso/{token}', title='Criar senha · Clube do Café')
def criar_senha(token: str):
    with layout_publico():
        try:
            with sessao() as s:
                usuario = adesao.abrir_convite(s, token)
        except NaoEncontrado:
            titulo_pagina('Link inválido ou já usado', 'Se você já criou a senha, entre pelo login.')
            return
        except ErroDeNegocio as erro:
            titulo_pagina('Link expirado', str(erro))
            return
        titulo_pagina('Bem-vindo ao Clube do Café', f'{usuario.nome} · {usuario.email}')
        with _secao('Crie a sua senha', 'Os termos do Clube você já aceitou ao assinar a proposta. Criada a '
                    'senha, já pode registrar contratos.'):  # fmt: skip
            senha = ui.input('Senha (pelo menos 8 caracteres)', password=True).props('outlined').classes('w-full')
            confirmacao = ui.input('Repita a senha', password=True).props('outlined').classes('w-full')

            def criar():
                resultado = {}

                def gravar():
                    with sessao() as s:
                        resultado['usuario'] = adesao.criar_senha(s, token, senha.value, confirmacao.value)

                if notificar_erros(gravar):
                    app.storage.user['usuario_id'] = resultado['usuario'].id
                    app.storage.user.pop('membro_id', None)
                    ui.navigate.to(INICIO[resultado['usuario'].papel])

            ui.button('Criar senha e entrar', on_click=criar).props('unelevated no-caps').classes('w-full')


@app.get('/adesao/anexo/{token}/{anexo_id}')
def baixar_anexo_signatario(token: str, anexo_id: int):
    try:
        with sessao() as s:
            anexo = adesao.anexo_para_signatario(s, token, anexo_id)
    except NaoEncontrado:
        return Response('Arquivo não encontrado.', status_code=404)
    return _arquivo(anexo)


def _arquivo(anexo) -> Response:
    return Response(
        anexo.conteudo,
        media_type=anexo.content_type,
        headers={'Content-Disposition': f'inline; filename="{anexo.nome_arquivo}"'},
    )


@ui.page('/emails', title='E-mails simulados · Clube do Café')
def caixa_de_emails():
    with layout_publico():
        try:
            with sessao() as s:
                lista = emails.caixa(s)
        except AcessoNegado:
            titulo_pagina('Página não encontrada')
            return
        with ui.row().classes('w-full items-end justify-between'):
            titulo_pagina('E-mails enviados (simulado)',
                          'Tudo o que o sistema mandaria por e-mail, mais recente primeiro. Clique no link para '
                          'seguir o fluxo como o destinatário.')  # fmt: skip
            ui.button('Atualizar', icon='refresh', on_click=ui.navigate.reload).props('flat no-caps')
        if not lista:
            ui.label('Nenhum e-mail ainda.').classes('text-grey-8')
            return

        destinatarios = {e.para_email: f'{e.para_nome} <{e.para_email}>' for e in reversed(lista)}
        presentes = {e.tipo for e in lista}
        tipos = {t.value: rotulo for t, rotulo in emails.ROTULO_TIPO.items() if t in presentes}
        with ui.row().classes('w-full gap-4'):
            para = ui.select({'': 'Todos os destinatários', **destinatarios}, value='', label='Para').classes(
                'w-full sm:w-80'
            )
            tipo = ui.select({'': 'Todos os tipos', **tipos}, value='', label='Tipo').classes('w-full sm:w-72')
        personas = {e for e, _, _ in auth.PERSONAS_DEMO}

        @ui.refreshable
        def mensagens():
            filtrados = [
                e
                for e in lista
                if (not para.value or e.para_email == para.value) and (not tipo.value or e.tipo == tipo.value)
            ]
            ui.label(f'{len(filtrados)} de {len(lista)} e-mails').classes('text-caption text-grey-7')
            if not filtrados:
                ui.label('Nenhum e-mail com esses filtros.').classes('text-grey-8')
            for email in filtrados:
                _email(email, email.para_email in personas)

        mensagens()
        para.on_value_change(mensagens.refresh)
        tipo.on_value_change(mensagens.refresh)


def _email(email, persona: bool):
    with ui.card().classes('w-full'):
        with ui.row().classes('w-full items-start justify-between no-wrap'):
            with ui.column().classes('gap-0'):
                ui.badge(emails.ROTULO_TIPO[email.tipo], color='grey-3', text_color='grey-9').classes('q-mb-xs')
                ui.label(email.assunto).classes('text-subtitle1 text-weight-medium')
                ui.label(f'Para {email.para_nome} <{email.para_email}>').classes('text-body2 text-grey-8')
            ui.label(_hora(email.criado_em)).classes('text-caption text-grey-7 text-right')
        ui.label(email.corpo).classes('text-body2')
        if not email.link:
            return
        rotulo = email.rotulo_link or 'Abrir'
        if email.registro_id and persona:
            # O link do registro pede login: na demonstração, entra como o destinatário e já abre o registro
            primeiro = email.para_nome.split()[0]
            ui.button(f'{rotulo} como {primeiro}', icon='login',
                      on_click=lambda: entrar_como(email.para_email, email.link)).props('unelevated no-caps')  # fmt: skip
        else:
            ui.button(rotulo, icon='open_in_new', on_click=lambda: ui.navigate.to(email.link)).props(
                'unelevated no-caps'
            )
