"""Telas 12, 12b, 12c e 13: propostas de adesão no backoffice. O comitê decide fora; o backoffice materializa."""

from datetime import UTC, date, datetime, timedelta

from fastapi import Response
from fastapi.responses import RedirectResponse
from nicegui import app, ui

from app.db import sessao
from app.domain import adesao as dominio
from app.domain.adesao import SituacaoProposta as S
from app.domain.formatos import formatar_documento, formatar_inteiro, formatar_telefone
from app.domain.models import Papel, PropostaAdesao, TipoPessoa, Usuario
from app.services import adesao, emails, eventos
from app.services.adesao import DadosDecisao
from app.services.erros import AcessoNegado, NaoEncontrado
from app.ui.componentes import bloco, campo, notificar_erros
from app.ui.tema import aviso_simulado, pagina, titulo_pagina, usuario_logado

COR = {
    S.AGUARDANDO_ASSINATURAS: 'grey-7',
    S.ASSINATURA_RECUSADA: 'grey-5',
    S.EXPIRADA: 'grey-5',
    S.EM_FILA_COMITE: 'accent',
    S.EM_DILIGENCIA: 'secondary',
    S.APROVADA: 'primary',
    S.RECUSADA: 'negative',
}


def _hora(momento) -> str:
    return momento.astimezone().strftime('%d/%m/%Y %H:%M') if momento else '—'


def _ha(momento) -> str:
    dias = (datetime.now(UTC) - momento).days
    return {0: 'hoje', 1: 'ontem'}.get(dias, f'há {dias} dias')


def selo(situacao: str):
    s = S(situacao)
    ui.badge(dominio.ROTULO[s], color=COR[s]).classes('text-body2 q-px-sm')


def _vinculo(sig) -> str:
    if sig.membro_id:
        return f'membro desde {sig.membro.membro_desde:%m/%Y}'
    return 'de fora da Câmara'


def _proponentes(p: PropostaAdesao) -> str:
    membros = sum(1 for x in p.proponentes() if x.membro_id)
    return {2: '2 membros', 1: '1 membro, 1 externo', 0: '2 externos'}[membros]


def _assinou(sig) -> tuple[str, str, str]:
    """Ícone, cor e dica de cada assinatura no cartão."""
    papel = dominio.rotulo_papel(sig.papel, sig.funcao)
    if sig.assinado_em:
        return 'check_circle', 'primary', f'{papel}: {sig.nome} assinou'
    if sig.recusado_em:
        return 'cancel', 'negative', f'{papel}: {sig.nome} recusou'
    return 'schedule', 'grey-5', f'{papel}: {sig.nome} ainda não assinou'


def _linha(icone: str, texto: str, classes: str = 'text-grey-8'):
    with ui.row().classes('items-center no-wrap gap-1'):
        ui.icon(icone, size='xs').classes('text-grey-6')
        ui.label(texto).classes(f'text-caption {classes}')


def _cartao(p: PropostaAdesao):
    with (
        ui.card()
        .classes('w-full q-pa-sm cursor-pointer hover:shadow-md gap-1')
        .props('flat bordered')
        .on('click', lambda p=p: ui.navigate.to(f'/backoffice/propostas/{p.id}'))
    ):
        ui.label(p.numero).classes('text-caption text-grey-7')
        ui.label(p.nome).classes('text-body2 text-weight-medium leading-tight')
        ui.label(f'{p.propriedade or "—"} · {local(p)}').classes('text-caption text-grey-8 leading-tight')
        situacao = S(p.situacao)
        if situacao == S.AGUARDANDO_ASSINATURAS:
            with ui.row().classes('items-center gap-1 q-mt-xs'):
                for sig in p.signatarios:
                    icone, cor, dica = _assinou(sig)
                    ui.icon(icone, color=cor, size='sm').tooltip(dica)
                feitas = sum(1 for x in p.signatarios if x.assinado_em)
                ui.label(f'{feitas} de {len(p.signatarios)}').classes('text-caption text-grey-8 q-ml-xs')
            perto = p.assinaturas_vencem_em - datetime.now(UTC) < timedelta(days=1)
            _linha('event', f'Link vence {_hora(p.assinaturas_vencem_em)}',
                   'text-negative text-weight-medium' if perto else 'text-grey-8')  # fmt: skip
        elif situacao == S.EM_DILIGENCIA:
            ui.label(p.diligencia_pedido or '').classes('text-caption text-secondary ellipsis-2-lines q-mt-xs')
            _linha('hourglass_empty', f'Pedido {_ha(p.atualizado_em)}')
        elif situacao == S.EM_FILA_COMITE:
            if p.sacas_safra:
                _linha('inventory_2', f'{formatar_inteiro(p.sacas_safra)} sacas/safra')
            _linha('group', f'Proponentes: {_proponentes(p)}')
            _linha('schedule', f'Entrou na fila {_ha(p.atualizado_em)}')
        elif situacao in (S.APROVADA, S.RECUSADA):
            with ui.row().classes('items-center gap-2 q-mt-xs'):
                selo(p.situacao)
                if p.reuniao_data:
                    ui.label(f'reunião {p.reuniao_data:%d/%m}').classes('text-caption text-grey-8')
        else:
            _linha('block', dominio.ROTULO[situacao], 'text-grey-7')
            _linha('event', _hora(p.atualizado_em), 'text-grey-7')


def _coluna(numero: int | None, titulo: str, explicacao: str, propostas: list[PropostaAdesao], destaque: bool = False):
    """Uma etapa do pipeline. Sem número, é a saída lateral (não seguiram)."""
    fundo = 'bg-orange-1' if destaque else ('bg-grey-2' if numero else 'bg-transparent')
    # Mesma borda em todas (transparente nas etapas), para as trilhas terem a mesma largura útil
    borda = '1px solid transparent' if numero else '1px dashed #bdbdbd'
    # A trilha desce até perto do fim da tela, mesmo vazia
    with (
        ui.column()
        .classes(f'{fundo} rounded-borders q-pa-sm gap-2 no-wrap')
        .style(f'border: {borda}; min-height: max(480px, calc(100vh - 230px))')
    ):
        with ui.row().classes('w-full items-center no-wrap gap-2').style('min-height: 22px'):
            if numero:
                cor = 'accent' if destaque else 'primary'
                ui.label(str(numero)).classes(
                    f'bg-{cor} text-white text-caption text-weight-bold rounded-full flex flex-center'
                ).style('width: 22px; height: 22px; flex: none')
            ui.label(titulo).classes(
                f'text-subtitle2 text-weight-bold {"text-primary" if numero else "text-grey-7"} leading-tight'
            )
            ui.space()
            ui.badge(str(len(propostas)), color='accent' if destaque and propostas else 'grey-6')
        # Altura fixa: os cartões começam na mesma linha em todas as colunas
        ui.label(explicacao).classes('text-caption text-grey-7 leading-tight').style('min-height: 2.6em')
        if not propostas:
            ui.label('Nenhuma.').classes('text-caption text-grey-5 q-pa-sm')
        for p in propostas:
            _cartao(p)


@pagina('/backoffice/propostas', Papel.OPERADOR, 'Propostas de adesão')
def fila(operador: Usuario):
    with sessao() as s:
        todas = adesao.listar(s, operador)
    por = {situacao: [p for p in todas if p.situacao == situacao] for situacao in S}
    limite = datetime.now(UTC) - timedelta(days=30)

    with ui.row().classes('w-full items-end justify-between'):
        titulo_pagina(
            'Propostas de adesão',
            'O comitê de admissão decide na reunião semanal; esta tela organiza o que ele precisa ver e registra a '
            'decisão depois.',
        )
        prontas = len(por[S.EM_FILA_COMITE])
        ui.button(f'Relatório para a reunião ({prontas})', icon='print',
                  on_click=lambda: ui.navigate.to('/backoffice/propostas/relatorio')).props(
            'unelevated no-caps' + ('' if prontas else ' disable'))  # fmt: skip

    nao_seguiram = sorted(por[S.ASSINATURA_RECUSADA] + por[S.EXPIRADA], key=lambda p: p.atualizado_em, reverse=True)
    decididas = sorted(
        [p for p in por[S.APROVADA] + por[S.RECUSADA] if p.decidido_em and p.decidido_em >= limite],
        key=lambda p: p.decidido_em,
        reverse=True,
    )
    # Grid de 5 trilhas iguais; abaixo de 5 x 220px, rola para o lado
    with (
        ui.element('div')
        .classes('w-full overflow-x-auto q-pb-sm')
        .style('display: grid; grid-template-columns: repeat(5, minmax(220px, 1fr)); gap: 12px')
    ):
        _coluna(1, 'Assinaturas', 'Candidato (na empresa, todos os que assinam por ela) e 2 proponentes, pelo link do e-mail.',
                por[S.AGUARDANDO_ASSINATURAS])  # fmt: skip
        _coluna(2, 'Em diligência', 'O comitê pediu mais informações. Com a resposta, volta para a etapa 3.',
                por[S.EM_DILIGENCIA])  # fmt: skip
        _coluna(3, 'Pronta para o comitê', 'Todas as assinaturas reunidas. Entra no relatório da reunião.',
                por[S.EM_FILA_COMITE], destaque=True)  # fmt: skip
        _coluna(4, 'Decididas', 'Últimos 30 dias. A aprovada vira conta de membro.', decididas)
        _coluna(None, 'Não seguiram', 'Proponente recusou ou o link venceu. Pode haver nova proposta.', nao_seguiram)


# Registrada antes de /backoffice/propostas/{proposta_id}, que capturaria "relatorio"
@pagina('/backoffice/propostas/relatorio', Papel.OPERADOR, 'Relatório do comitê')
def relatorio(operador: Usuario):
    """Tela 12b: para imprimir e levar à reunião semanal."""
    with sessao() as s:
        prontas = [
            adesao.obter(s, operador, p.id) for p in adesao.listar(s, operador) if p.situacao == S.EM_FILA_COMITE
        ]
        checagens = {p.id: adesao.conferencias(s, p) for p in prontas}
    with ui.row().classes('w-full items-end justify-between'):
        titulo_pagina(
            'Relatório para a reunião do comitê de admissão',
            f'{len(prontas)} proposta(s) prontas · gerado por {operador.nome} em {datetime.now():%d/%m/%Y %H:%M}',
        )
        ui.button('Imprimir', icon='print', on_click=lambda: ui.run_javascript('window.print()')).props(
            'unelevated no-caps'
        ).classes('nao-imprimir')
    for i, p in enumerate(prontas, start=1):
        with bloco(f'{i}. {p.numero} — {p.nome}'):
            with ui.element('div').classes('grid grid-cols-1 sm:grid-cols-3 gap-4 w-full'):
                campo('Propriedade', f'{p.propriedade or "—"} · {local(p)}')
                campo('Volume por safra', f'{formatar_inteiro(p.sacas_safra)} sacas' if p.sacas_safra else '')
                campo('Atuação', p.atuacao.value.capitalize())
            if p.tipo_pessoa == TipoPessoa.PJ:
                assinam = ', '.join(f'{c.nome} ({c.funcao.lower()})' for c in p.candidatos())
                ui.label(f'Assinam pela empresa: {assinam}').classes('text-body2')
            for sig in p.proponentes():
                ui.label(f'{dominio.PAPEIS[sig.papel]}: {sig.nome} · {_vinculo(sig)} · carta anexada · '
                         f'assinou em {_hora(sig.assinado_em)}').classes('text-body2')  # fmt: skip
            if p.diligencia_resposta:
                ui.label(f'Diligência: {p.diligencia_pedido} → {p.diligencia_resposta}').classes('text-body2')
            for ok, texto in checagens[p.id]:
                ui.label(('✓ ' if ok else '⚠ ') + texto).classes(
                    'text-caption ' + ('text-grey-8' if ok else 'text-accent')
                )


@app.get('/backoffice/anexos/{anexo_id}')
def baixar_anexo(anexo_id: int):
    usuario = usuario_logado()
    if usuario is None:
        return RedirectResponse('/login')
    try:
        with sessao() as s:
            anexo = adesao.anexo_para_backoffice(s, usuario, anexo_id)
    except (NaoEncontrado, AcessoNegado):
        return Response('Arquivo não encontrado.', status_code=404)
    return Response(
        anexo.conteudo, media_type=anexo.content_type,
        headers={'Content-Disposition': f'inline; filename="{anexo.nome_arquivo}"'},
    )  # fmt: skip


def local(p) -> str:
    """Município/UF no Brasil; cidade e país para quem é do exterior."""
    return f'{p.cidade}/{p.uf}' if p.uf else f'{p.cidade}, {p.pais}'


def dados_candidato(p: PropostaAdesao):
    grade = 'grid grid-cols-1 sm:grid-cols-3 gap-4 w-full'
    with bloco('O que o candidato informou'), ui.element('div').classes(grade):
        campo('Nome ou razão social', p.nome)
        campo('CPF ou CNPJ', formatar_documento(p.documento))
        campo('Atuação', p.atuacao.value.capitalize())
        campo('E-mail', p.email)
        campo('Telefone', formatar_telefone(p.telefone))
        campo('Fazenda', p.propriedade)
        campo('Município', local(p))
        campo('Volume por safra', f'{formatar_inteiro(p.sacas_safra)} sacas' if p.sacas_safra else '')
        if p.latitude is not None:
            campo('Coordenadas da propriedade', f'{p.latitude}, {p.longitude}')
        campo('Termos, LGPD e estatuto', f'Aceitos no envio, em {p.termos_aceitos_em.astimezone():%d/%m/%Y %H:%M}'
              if p.termos_aceitos_em else 'Proposta anterior ao aceite no envio')  # fmt: skip
        if p.tipo_pessoa == TipoPessoa.PJ:
            campo(
                'Quem assina pela empresa',
                '; '.join(f'{c.nome} ({c.funcao}), CPF {formatar_documento(c.cpf or "")}' for c in p.candidatos()),
            )
        if p.corretor_nome:
            campo('Preenchida por', f'{p.corretor_nome} (corretor), {p.corretor_email}')


def proponentes(p: PropostaAdesao, com_links: bool = True):
    with bloco('Assinaturas e proponentes'):
        for sig in p.signatarios:
            carta = next((a for a in p.anexos if a.signatario_id == sig.id), None)
            with ui.row().classes('w-full items-start no-wrap gap-2'):
                if sig.assinado_em:
                    ui.icon('check_circle', color='primary').classes('q-mt-xs')
                elif sig.recusado_em:
                    ui.icon('cancel', color='negative').classes('q-mt-xs')
                else:
                    ui.icon('radio_button_unchecked', color='grey-6').classes('q-mt-xs')
                with ui.column().classes('gap-0'):
                    vinculo = '' if sig.papel == 'candidato' else f' · {_vinculo(sig)}'
                    rotulo = dominio.rotulo_papel(sig.papel, sig.funcao)
                    ui.label(f'{sig.nome} · {rotulo}{vinculo}').classes('text-body2')
                    if sig.assinado_em:
                        ui.label(f'Assinou em {_hora(sig.assinado_em)}').classes('text-caption text-grey-7')
                    elif sig.recusado_em:
                        ui.label(f'Recusou em {_hora(sig.recusado_em)}').classes('text-caption text-negative')
                    else:
                        ui.label('Assinatura pendente').classes('text-caption text-grey-7')
                    if carta and com_links:
                        ui.link(f'Carta: {carta.nome_arquivo}', f'/backoffice/anexos/{carta.id}', new_tab=True).classes(
                            'text-caption'
                        )


@pagina('/backoffice/propostas/{proposta_id}', Papel.OPERADOR, 'Proposta de adesão')
def detalhe(operador: Usuario, proposta_id: int):
    try:
        with sessao() as s:
            p = adesao.obter(s, operador, proposta_id)
            checagens = adesao.conferencias(s, p)
            historico = eventos.da_entidade(s, operador, 'proposta', proposta_id)
            enviados = emails.da_proposta(s, proposta_id)
    except NaoEncontrado:
        titulo_pagina('Proposta não encontrada')
        return

    with ui.row().classes('w-full items-center gap-2'):
        ui.link('Propostas de adesão', '/backoffice/propostas').classes('text-primary')
        ui.label('›').classes('text-grey-6')
        ui.label(p.numero).classes('text-grey-8')
    with ui.row().classes('w-full items-center justify-between'):
        titulo_pagina(p.nome, f'Proposta {p.numero} · recebida em {_hora(p.criado_em)}')
        selo(p.situacao)

    if p.situacao == S.EM_FILA_COMITE:
        with bloco('Próximo passo'):
            ui.label('A decisão de mérito é do comitê, na reunião semanal. Antes dela, o backoffice pode pedir mais '
                     'dados ao candidato; depois, registra o que o comitê decidiu.')  # fmt: skip
            with ui.row().classes('w-full justify-end'):
                ui.button(
                    'Pedir diligência', icon='help_outline', on_click=lambda: dialogo_diligencia(operador, p.id)
                ).props('flat no-caps')
                ui.button('Registrar a decisão do comitê', icon='gavel',
                          on_click=lambda: ui.navigate.to(f'/backoffice/propostas/{p.id}/decisao')).props(
                    'unelevated no-caps')  # fmt: skip

    if p.situacao in (S.APROVADA, S.RECUSADA):
        with bloco('Decisão do comitê'), ui.element('div').classes('grid grid-cols-1 sm:grid-cols-3 gap-4 w-full'):
            campo('Decisão', dominio.ROTULO[S(p.situacao)])
            campo('Reunião', f'{p.reuniao_data:%d/%m/%Y}' if p.reuniao_data else '')
            campo('Presentes', p.reuniao_presentes)
            campo('Parecer', p.parecer)
            if p.motivo_recusa:
                campo('Motivo da recusa (interno)', p.motivo_recusa)
            campo('Lançado por', f'{p.decidido_por.nome if p.decidido_por else "—"}, em {_hora(p.decidido_em)}')
            if p.membro:
                campo(
                    'Membro criado',
                    f'{p.membro.nome} · termos {"pendentes" if p.membro.termos_pendentes() else "assinados"}',
                )

    with bloco('Conferências automáticas'):
        for ok, texto in checagens:
            with ui.row().classes('no-wrap items-start gap-2'):
                ui.icon('check' if ok else 'warning', color='primary' if ok else 'accent').classes('q-mt-xs')
                ui.label(texto).classes('text-body2')

    dados_candidato(p)
    proponentes(p)

    if p.diligencia_pedido:
        with bloco('Diligência'):
            campo('Pedido', p.diligencia_pedido)
            campo(
                'Resposta', p.diligencia_resposta or ('Aguardando' if p.situacao == S.EM_DILIGENCIA else 'Com anexos')
            )

    outros = [a for a in p.anexos if a.tipo != 'carta']
    if outros:
        with bloco('Outros documentos'):
            for a in outros:
                origem = 'resposta à diligência' if a.tipo == 'diligencia' else 'enviado com a proposta'
                ui.link(f'{a.nome_arquivo} ({origem})', f'/backoffice/anexos/{a.id}', new_tab=True)

    with bloco('E-mails enviados (simulado)'):
        aviso_simulado(
            'Na versão final, estes e-mails saem de verdade. Aqui, o link abre a tela que o destinatário veria.'
        )
        for e in enviados:
            with ui.row().classes('w-full items-center no-wrap gap-2'):
                with ui.column().classes('gap-0 col'):
                    ui.label(e.assunto).classes('text-body2')
                    ui.label(f'Para {e.para_nome} <{e.para_email}> · {_hora(e.criado_em)}').classes(
                        'text-caption text-grey-7'
                    )
                if e.link:
                    ui.button(e.rotulo_link or 'Abrir', on_click=lambda link=e.link: ui.navigate.to(link)).props(
                        'flat dense no-caps color=accent'
                    )

    with bloco('Histórico'), ui.column().classes('gap-3 w-full'):
        for evento, nome in historico:
            with ui.row().classes('no-wrap items-start gap-3'):
                ui.icon('circle', size='10px', color='secondary').classes('q-mt-sm')
                with ui.column().classes('gap-0'):
                    ui.label(evento.descricao).classes('text-body2')
                    ui.label(f'{_hora(evento.momento)} · {nome or "Sistema"}').classes('text-caption text-grey-7')


def dialogo_diligencia(operador: Usuario, proposta_id: int):
    with ui.dialog() as dialogo, ui.card().classes('w-full max-w-lg'):
        ui.label('Pedir diligência').classes('text-h6')
        ui.label('O candidato recebe um e-mail com o pedido e responde por um link. A proposta sai da fila do comitê '
                 'até a resposta.').classes('text-body2')  # fmt: skip
        pedido = ui.textarea('O que precisa ser esclarecido ou enviado').props('outlined autogrow').classes('w-full')

        def enviar():
            def gravar():
                with sessao() as s:
                    adesao.pedir_diligencia(s, operador, proposta_id, pedido.value)

            if notificar_erros(gravar):
                dialogo.close()
                ui.notify('Diligência pedida.', type='positive')
                ui.navigate.reload()

        with ui.row().classes('w-full justify-end'):
            ui.button('Voltar', on_click=dialogo.close).props('flat no-caps')
            ui.button('Enviar pedido', on_click=enviar).props('unelevated no-caps')
    dialogo.open()


@pagina('/backoffice/propostas/{proposta_id}/decisao', Papel.OPERADOR, 'Registrar decisão')
def decisao(operador: Usuario, proposta_id: int):
    """Tela 12c: materializa uma decisão já tomada pelo comitê. Não é o backoffice decidindo o mérito."""
    try:
        with sessao() as s:
            p = adesao.obter(s, operador, proposta_id)
    except NaoEncontrado:
        titulo_pagina('Proposta não encontrada')
        return
    with ui.row().classes('w-full items-center gap-2'):
        ui.link('Propostas de adesão', '/backoffice/propostas').classes('text-primary')
        ui.label('›').classes('text-grey-6')
        ui.link(p.numero, f'/backoffice/propostas/{p.id}').classes('text-primary')
        ui.label('›').classes('text-grey-6')
        ui.label('Registrar decisão').classes('text-grey-8')
    titulo_pagina('Registrar a decisão do comitê', f'{p.numero} · {p.nome}')
    if p.situacao != S.EM_FILA_COMITE:
        ui.label(f'Esta proposta está em "{dominio.ROTULO[S(p.situacao)]}" e não aceita decisão agora.')
        return
    aviso_simulado('Esta tela materializa uma decisão já tomada pelo comitê na reunião. A referência à reunião é '
                   'obrigatória.')  # fmt: skip

    with ui.card().classes('w-full'):
        with ui.element('div').classes('grid grid-cols-1 sm:grid-cols-2 gap-4 w-full'):
            data = ui.input('Data da reunião', value=date.today().isoformat()).props('outlined type=date')
            presentes = ui.input('Presentes').props('outlined')
        parecer = ui.textarea('Parecer do comitê (opcional, interno)').props('outlined autogrow').classes('w-full')
        escolha = ui.radio({'aprovar': 'Aprovar', 'recusar': 'Recusar'}, value='aprovar').props('inline')
        motivo = ui.textarea('Motivo da recusa (obrigatório, interno; o candidato recebe só um aviso curto)')
        motivo.props('outlined autogrow').classes('w-full').bind_visibility_from(escolha, 'value', value='recusar')
        ui.label('Ao aprovar, a conta de membro é criada sem senha e o candidato recebe o link para criar a senha. '
                 'Os termos ele já aceitou ao assinar a proposta.').classes('text-caption text-grey-7')  # fmt: skip

        def materializar():
            def gravar():
                with sessao() as s:
                    adesao.registrar_decisao(
                        s, operador, proposta_id,
                        DadosDecisao(
                            decisao=escolha.value,
                            reuniao_data=date.fromisoformat(data.value) if data.value else None,
                            reuniao_presentes=presentes.value or '',
                            parecer=parecer.value or '',
                            motivo_recusa=motivo.value or '',
                        ),
                    )  # fmt: skip

            if notificar_erros(gravar):
                ui.notify('Decisão registrada.', type='positive')
                ui.navigate.to(f'/backoffice/propostas/{proposta_id}')

        with ui.row().classes('w-full justify-end'):
            ui.button('Voltar', on_click=lambda: ui.navigate.to(f'/backoffice/propostas/{proposta_id}')).props(
                'flat no-caps'
            )
            ui.button('Materializar decisão', icon='gavel', on_click=materializar).props('unelevated no-caps')
