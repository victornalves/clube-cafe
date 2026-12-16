"""Telas 12, 12b, 12c e 13: propostas de adesão no backoffice. O comitê decide fora; o backoffice materializa."""

from datetime import UTC, date, datetime, timedelta
from html import escape

from fastapi import Response
from fastapi.responses import RedirectResponse
from nicegui import app, ui

from app.db import sessao
from app.domain import adesao as dominio
from app.domain.adesao import SituacaoProposta as S
from app.domain.catalogos import ATUACOES
from app.domain.formatos import formatar_documento, formatar_telefone
from app.domain.models import AnexoProposta, Papel, PropostaAdesao, RelatorioComite, TipoPessoa, Usuario
from app.services import adesao, comite, emails, eventos, visualizacao
from app.services.adesao import DadosDecisao
from app.services.erros import AcessoNegado, ErroDeNegocio, NaoEncontrado
from app.ui.componentes import aviso, bloco, botao, cabecalho, campo, notificar_erros, vazio, visualizar
from app.ui.tema import aviso_simulado, pagina, usuario_logado

# Selo de cada situação, nas cores do styleguide
CLASSE = {
    S.AGUARDANDO_ASSINATURAS: 'aguardando',
    S.EM_DILIGENCIA: 'ocorrencia',
    S.EM_FILA_COMITE: 'assinado',
    S.APROVADA: 'registrado',
    S.RECUSADA: 'cancelado',
    S.ASSINATURA_RECUSADA: 'distratado',
    S.EXPIRADA: 'rascunho',
}


def _hora(momento) -> str:
    return momento.astimezone().strftime('%d/%m/%Y %H:%M') if momento else '—'


def _ha(momento) -> str:
    dias = (datetime.now(UTC) - momento).days
    return {0: 'hoje', 1: 'ontem'}.get(dias, f'há {dias} dias')


def selo(situacao: str):
    s = S(situacao)
    ui.html(f'<span class="cc-selo {CLASSE[s]}">{escape(dominio.ROTULO[s])}</span>')


def _vinculo(sig) -> str:
    if sig.membro_id:
        return f'membro desde {sig.membro.membro_desde:%m/%Y}'
    return 'de fora do Clube'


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


def _linha(icone: str, texto: str, classes: str = ''):
    with ui.row().classes('items-center no-wrap gap-1 cc-kanban-linha'):
        ui.icon(icone, size='16px')
        ui.label(texto).classes(classes)


def _cartao(p: PropostaAdesao):
    with (
        ui.element('a')
        .classes('cc-kanban-cartao')
        .props(f'href="/backoffice/propostas/{p.id}" aria-label="{escape(p.numero or "")}: {escape(p.nome)}"')
    ):
        ui.label(p.numero).classes('cc-num')
        ui.label(p.nome).classes('nome')
        ui.label(f'{atuacoes(p)} · {local(p)}').classes('resumo')
        situacao = S(p.situacao)
        if situacao == S.AGUARDANDO_ASSINATURAS:
            with ui.row().classes('items-center gap-1'):
                for sig in p.signatarios:
                    icone, cor, dica = _assinou(sig)
                    ui.icon(icone, color=cor, size='20px').tooltip(dica)
                feitas = sum(1 for x in p.signatarios if x.assinado_em)
                ui.label(f'{feitas} de {len(p.signatarios)}').classes('cc-kanban-linha q-ml-xs')
            perto = p.assinaturas_vencem_em - datetime.now(UTC) < timedelta(days=1)
            _linha(
                'event',
                f'Link vence {_hora(p.assinaturas_vencem_em)}',
                'text-negative text-weight-bold' if perto else '',
            )
        elif situacao == S.EM_DILIGENCIA:
            ui.label(p.diligencia_pedido or '').classes('resumo ellipsis-2-lines')
            _linha('hourglass_empty', f'Pedido {_ha(p.atualizado_em)}')
        elif situacao == S.EM_FILA_COMITE:
            _linha('group', f'Proponentes: {_proponentes(p)}')
            _linha('schedule', f'Entrou na fila {_ha(p.atualizado_em)}')
        elif situacao in (S.APROVADA, S.RECUSADA):
            with ui.row().classes('items-center gap-2'):
                selo(p.situacao)
                if p.reuniao_data:
                    ui.label(f'reunião {p.reuniao_data:%d/%m}').classes('cc-kanban-linha')
        else:
            _linha('block', dominio.ROTULO[situacao])
            _linha('event', _hora(p.atualizado_em))


def _coluna(numero: int | None, titulo: str, explicacao: str, propostas: list[PropostaAdesao], destaque: bool = False):
    """Uma etapa do pipeline. Sem número, é a saída lateral (não seguiram)."""
    tipo = 'destaque' if destaque else ('' if numero else 'lateral')
    with ui.element('section').classes(f'cc-kanban-coluna {tipo}').props(f'aria-label="{escape(titulo)}"'):
        with ui.row().classes('w-full items-center no-wrap gap-2'):
            if numero:
                ui.label(str(numero)).classes('cc-kanban-numero')
            ui.label(titulo).classes('cc-kanban-titulo')
            ui.space()
            ui.label(str(len(propostas))).classes('cc-kanban-total')
        ui.label(explicacao).classes('cc-kanban-explicacao')
        if not propostas:
            ui.label('Nenhuma.').classes('cc-kanban-linha q-pa-sm')
        for p in propostas:
            _cartao(p)


@pagina('/backoffice/propostas', Papel.OPERADOR, 'Propostas de adesão')
def fila(operador: Usuario):
    with sessao() as s:
        todas = adesao.listar(s, operador)
        relatorios = comite.listar(s, operador)
    por = {situacao: [p for p in todas if p.situacao == situacao] for situacao in S}
    limite = datetime.now(UTC) - timedelta(days=30)
    prontas = len(por[S.EM_FILA_COMITE])

    acoes = cabecalho(
        'Propostas de adesão',
        'O comitê de admissão decide na reunião semanal; esta tela organiza o que ele precisa ver e registra a '
        'decisão depois.',
    )
    with acoes:
        b = botao(f'Gerar relatório do comitê ({prontas})', lambda: dialogo_relatorio(operador), icone_nome='print')
        if not prontas:
            b.disable()
            b.tooltip('Nenhuma proposta pronta para o comitê')

    nao_seguiram = sorted(por[S.ASSINATURA_RECUSADA] + por[S.EXPIRADA], key=lambda p: p.atualizado_em, reverse=True)
    decididas = sorted(
        [p for p in por[S.APROVADA] + por[S.RECUSADA] if p.decidido_em and p.decidido_em >= limite],
        key=lambda p: p.decidido_em,
        reverse=True,
    )
    with ui.element('div').classes('cc-kanban w-full'):
        _coluna(1, 'Assinaturas', 'Candidato (na empresa, todos os que assinam por ela) e 2 proponentes, pelo link do e-mail.',
                por[S.AGUARDANDO_ASSINATURAS])  # fmt: skip
        _coluna(2, 'Em diligência', 'O comitê pediu mais informações. Com a resposta, volta para a etapa 3.',
                por[S.EM_DILIGENCIA])  # fmt: skip
        _coluna(3, 'Pronta para o comitê', 'Todas as assinaturas reunidas. Entra no relatório da reunião.',
                por[S.EM_FILA_COMITE], destaque=True)  # fmt: skip
        _coluna(4, 'Decididas', 'Últimos 30 dias. A aprovada vira conta de membro.', decididas)
        _coluna(None, 'Não seguiram', 'Proponente recusou ou o link venceu. Pode haver nova proposta.', nao_seguiram)

    historico_relatorios(operador, relatorios)


def historico_relatorios(operador: Usuario, relatorios: list[RelatorioComite]):
    with bloco('Relatórios do comitê', subtitulo='Cada relatório gerado fica guardado, com o PDF como saiu.'):
        if not relatorios:
            vazio('Nenhum relatório gerado ainda. Gere o primeiro antes da reunião.')
            return
        with ui.element('div').classes('cc-lista w-full'):
            for r in relatorios:
                with ui.element('div').classes('cc-lista-item'):
                    ui.icon('picture_as_pdf', color='primary', size='24px')
                    with ui.column().classes('col gap-0'):
                        reuniao = f' · reunião de {r.reuniao_data:%d/%m/%Y}' if r.reuniao_data else ''
                        ui.label(f'{r.numero}{reuniao}').classes('text-weight-bold')
                        n = len(r.propostas)
                        detalhes = (f'{n} proposta{"s" if n != 1 else ""} · {r.paginas} página{"s" if r.paginas != 1 else ""}'
                                    f'{" · com anexos" if r.com_anexos else ""} · {r.gerado_por.nome}, {_hora(r.gerado_em)}')  # fmt: skip
                        ui.label(detalhes).classes('text-caption text-grey-8')
                        if r.anexos_fora:
                            ui.label('Fora do PDF: ' + '; '.join(r.anexos_fora)).classes('text-caption text-accent')
                    botao('Ver', lambda r=r: ver_relatorio(operador, r.id), tipo='texto', icone_nome='visibility',
                          compacto=True)  # fmt: skip


def ver_relatorio(operador: Usuario, relatorio_id: int):
    with sessao() as s:
        r = comite.obter(s, operador, relatorio_id)
        numero, total = r.numero, visualizacao.numero_de_paginas(r.pdf)
    imagens = [f'/backoffice/comite/{relatorio_id}/pagina/{i}' for i in range(1, total + 1)]
    return visualizar(f'Relatório {numero}', imagens, f'/backoffice/comite/{relatorio_id}/pdf?baixar=1')


def dialogo_relatorio(operador: Usuario):
    """Gera o relatório da reunião. Se nada mudou desde o último, pergunta antes de gerar outro igual."""
    with sessao() as s:
        previa = comite.preparar(s, operador, com_anexos=True)
        nomes = [f'{p.numero} — {p.nome}' for p in previa.propostas]
        anexos = sum(len(p.anexos) for p in previa.propostas)
    pagina_atual = ui.context.slot.parent  # o visualizador abre na página, não dentro deste diálogo

    def abrir(relatorio_id: int):
        dialogo.close()
        with pagina_atual:
            ver_relatorio(operador, relatorio_id).on('hide', ui.navigate.reload)

    with ui.dialog() as dialogo, ui.card().classes('w-full cc-pilha').style('max-width: 560px'):
        ui.label('Gerar relatório do comitê').classes('text-h6')
        ui.label(f'{len(nomes)} proposta{"s" if len(nomes) != 1 else ""} pronta{"s" if len(nomes) != 1 else ""} '
                 'para a reunião:').classes('text-body2')  # fmt: skip
        with ui.column().classes('gap-0 q-pl-sm'):
            for nome in nomes:
                ui.label(f'• {nome}').classes('text-body2')
        data = ui.input('Data da reunião (opcional)').props('outlined type=date stack-label').classes('w-full')
        com_anexos = ui.checkbox(f'Juntar as cartas e documentos no mesmo PDF ({anexos} anexo{"s" if anexos != 1 else ""}), '
                                 'para imprimir', value=True)  # fmt: skip
        ui.label(
            'O PDF traz o resumo por situação e uma ficha por proposta, com espaço para anotar a decisão.'
        ).classes('text-caption text-grey-7')
        repetido = ui.column().classes('w-full gap-2')

        def gerar(repetir: bool = False):
            try:
                with sessao() as s:
                    r = comite.gerar(
                        s, operador, date.fromisoformat(data.value) if data.value else None,
                        com_anexos=com_anexos.value, repetir=repetir,
                    )  # fmt: skip
                    relatorio_id = r.id
            except comite.RelatorioIdentico as e:
                anterior = e
                repetido.clear()
                with repetido:
                    aviso(
                        'Nada mudou desde o último relatório',
                        f'O {anterior.numero}, gerado em {_hora(anterior.gerado_em)}, tem exatamente as mesmas '
                        'propostas, na mesma versão. Quer abrir esse ou gerar outro igual?',
                        tom='atencao',
                    )
                    with ui.row().classes('w-full justify-end gap-2'):
                        botao(f'Abrir o {anterior.numero}', lambda: abrir(anterior.id),
                              tipo='secundario', compacto=True)  # fmt: skip
                        botao('Gerar outro igual', lambda: gerar(repetir=True), tipo='texto', compacto=True)
                return
            except ErroDeNegocio as e:
                ui.notify(str(e), type='negative')
                return
            ui.notify('Relatório gerado e guardado.', type='positive')
            abrir(relatorio_id)

        with ui.row().classes('w-full justify-end gap-2'):
            botao('Voltar', dialogo.close, tipo='texto')
            botao('Gerar PDF', gerar, icone_nome='picture_as_pdf')
    dialogo.open()


# Registrada antes de /backoffice/propostas/{proposta_id}, que capturaria "relatorio"
@app.get('/backoffice/propostas/relatorio')
def relatorio_antigo():
    return RedirectResponse('/backoffice/propostas')


def _operador():
    usuario = usuario_logado()
    return usuario if usuario is not None and usuario.papel == Papel.OPERADOR else None


@app.get('/backoffice/comite/{relatorio_id}/pdf')
def pdf_relatorio(relatorio_id: int, baixar: int = 0):
    operador = _operador()
    if operador is None:
        return RedirectResponse('/login')
    try:
        with sessao() as s:
            r = comite.obter(s, operador, relatorio_id)
            pdf, numero = r.pdf, r.numero
    except NaoEncontrado:
        return Response('Relatório não encontrado.', status_code=404)
    modo = 'attachment' if baixar else 'inline'
    return Response(pdf, media_type='application/pdf',
                    headers={'Content-Disposition': f'{modo}; filename="{numero}.pdf"'})  # fmt: skip


@app.get('/backoffice/comite/{relatorio_id}/pagina/{n}')
def pagina_relatorio(relatorio_id: int, n: int):
    operador = _operador()
    if operador is None:
        return Response(status_code=401)
    try:
        with sessao() as s:
            imagens = visualizacao.paginas(comite.obter(s, operador, relatorio_id).pdf)
    except NaoEncontrado:
        return Response('Relatório não encontrado.', status_code=404)
    if not 1 <= n <= len(imagens):
        return Response('Página não encontrada.', status_code=404)
    return Response(imagens[n - 1], media_type='image/png', headers={'Cache-Control': 'private, max-age=3600'})


@app.get('/backoffice/anexos/{anexo_id}')
def baixar_anexo(anexo_id: int, baixar: int = 0):
    usuario = usuario_logado()
    if usuario is None:
        return RedirectResponse('/login')
    try:
        with sessao() as s:
            anexo = adesao.anexo_para_backoffice(s, usuario, anexo_id)
    except (NaoEncontrado, AcessoNegado):
        return Response('Arquivo não encontrado.', status_code=404)
    modo = 'attachment' if baixar else 'inline'
    return Response(
        anexo.conteudo, media_type=anexo.content_type,
        headers={'Content-Disposition': f'{modo}; filename="{anexo.nome_arquivo}"'},
    )  # fmt: skip


@app.get('/backoffice/anexos/{anexo_id}/pagina/{n}')
def pagina_anexo(anexo_id: int, n: int):
    """Uma página do anexo como imagem (PDF renderizado no servidor; JPG e PNG vão como estão)."""
    usuario = usuario_logado()
    if usuario is None:
        return Response(status_code=401)
    try:
        with sessao() as s:
            anexo = adesao.anexo_para_backoffice(s, usuario, anexo_id)
    except (NaoEncontrado, AcessoNegado):
        return Response('Arquivo não encontrado.', status_code=404)
    if anexo.content_type != 'application/pdf':
        return Response(anexo.conteudo, media_type=anexo.content_type) if n == 1 else Response(status_code=404)
    imagens = visualizacao.paginas(anexo.conteudo)
    if not 1 <= n <= len(imagens):
        return Response('Página não encontrada.', status_code=404)
    return Response(imagens[n - 1], media_type='image/png', headers={'Cache-Control': 'private, max-age=3600'})


def ver_anexo(operador: Usuario, anexo: AnexoProposta):
    """Abre o anexo na própria tela, sem baixar."""
    total = 1
    if anexo.content_type == 'application/pdf':
        with sessao() as s:
            completo = adesao.anexo_para_backoffice(s, operador, anexo.id)
            try:
                total = visualizacao.numero_de_paginas(completo.conteudo)
            except Exception:  # noqa: BLE001 — PDF que não abre: oferece só o download
                ui.notify('Este PDF não abre na tela. Baixe o arquivo para ver.', type='warning')
                ui.navigate.to(f'/backoffice/anexos/{anexo.id}?baixar=1', new_tab=True)
                return
    visualizar(anexo.nome_arquivo, [f'/backoffice/anexos/{anexo.id}/pagina/{i}' for i in range(1, total + 1)],
               f'/backoffice/anexos/{anexo.id}?baixar=1')  # fmt: skip


def atuacoes(p: PropostaAdesao) -> str:
    return ', '.join(ATUACOES.get(a, a) for a in p.atuacoes) or '—'


def local(p) -> str:
    """Município/UF no Brasil; cidade e país para quem é do exterior."""
    return f'{p.cidade}/{p.uf}' if p.uf else f'{p.cidade}, {p.pais}'


def dados_candidato(p: PropostaAdesao):
    grade = 'grid grid-cols-1 sm:grid-cols-3 gap-4 w-full'
    with bloco('O que o candidato informou'), ui.element('div').classes(grade):
        campo('Nome ou razão social', p.nome)
        campo('CPF ou CNPJ', formatar_documento(p.documento))
        campo('Atuação', atuacoes(p))
        campo('E-mail', p.email)
        campo('Telefone', formatar_telefone(p.telefone))
        campo('Município', local(p))
        campo('Termos, LGPD e estatuto', f'Aceitos no envio, em {p.termos_aceitos_em.astimezone():%d/%m/%Y %H:%M}'
              if p.termos_aceitos_em else 'Proposta anterior ao aceite no envio')  # fmt: skip
        if p.tipo_pessoa == TipoPessoa.PJ:
            campo(
                'Quem assina pela empresa',
                '; '.join(f'{c.nome} ({c.funcao}), CPF {formatar_documento(c.cpf or "")}' for c in p.candidatos()),
            )
        if p.corretor_nome:
            campo('Preenchida por', f'{p.corretor_nome} (corretor), {p.corretor_email}')


def proponentes(p: PropostaAdesao, operador: Usuario):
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
                    if carta:
                        botao(f'Ver a carta ({carta.nome_arquivo})', lambda c=carta: ver_anexo(operador, c),
                              tipo='texto', icone_nome='visibility', compacto=True)  # fmt: skip


@pagina('/backoffice/propostas/{proposta_id}', Papel.OPERADOR, 'Proposta de adesão')
def detalhe(operador: Usuario, proposta_id: int):
    try:
        with sessao() as s:
            p = adesao.obter(s, operador, proposta_id)
            checagens = adesao.conferencias(s, p)
            historico = eventos.da_entidade(s, operador, 'proposta', proposta_id)
            enviados = emails.da_proposta(s, proposta_id)
    except NaoEncontrado:
        cabecalho('Proposta não encontrada', trilha=[('Propostas de adesão', '/backoffice/propostas')])
        return

    acoes = cabecalho(p.nome, f'Proposta {p.numero} · recebida em {_hora(p.criado_em)}',
                      trilha=[('Propostas de adesão', '/backoffice/propostas'), (p.numero, None)])  # fmt: skip
    with acoes:
        selo(p.situacao)

    if p.situacao == S.EM_FILA_COMITE:
        with bloco('Próximo passo'):
            ui.label('A decisão de mérito é do comitê, na reunião semanal. Antes dela, o backoffice pode pedir mais '
                     'dados ao candidato; depois, registra o que o comitê decidiu.')  # fmt: skip
            with ui.row().classes('w-full justify-end gap-2'):
                botao('Pedir diligência', lambda: dialogo_diligencia(operador, p.id), tipo='texto',
                      icone_nome='help_outline')  # fmt: skip
                botao('Registrar a decisão do comitê', lambda: ui.navigate.to(f'/backoffice/propostas/{p.id}/decisao'),
                      icone_nome='gavel')  # fmt: skip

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
    proponentes(p, operador)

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
                botao(
                    f'{a.nome_arquivo} ({origem})',
                    lambda a=a: ver_anexo(operador, a),
                    tipo='texto',
                    icone_nome='visibility',
                    compacto=True,
                )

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

        with ui.row().classes('w-full justify-end gap-2'):
            botao('Voltar', dialogo.close, tipo='texto')
            botao('Enviar pedido', enviar)
    dialogo.open()


@pagina('/backoffice/propostas/{proposta_id}/decisao', Papel.OPERADOR, 'Registrar decisão')
def decisao(operador: Usuario, proposta_id: int):
    """Tela 12c: materializa uma decisão já tomada pelo comitê. Não é o backoffice decidindo o mérito."""
    try:
        with sessao() as s:
            p = adesao.obter(s, operador, proposta_id)
    except NaoEncontrado:
        cabecalho('Proposta não encontrada', trilha=[('Propostas de adesão', '/backoffice/propostas')])
        return
    cabecalho('Registrar a decisão do comitê', f'{p.numero} · {p.nome}',
              trilha=[('Propostas de adesão', '/backoffice/propostas'), (p.numero, f'/backoffice/propostas/{p.id}'),
                      ('Registrar decisão', None)])  # fmt: skip
    if p.situacao != S.EM_FILA_COMITE:
        ui.label(f'Esta proposta está em "{dominio.ROTULO[S(p.situacao)]}" e não aceita decisão agora.')
        return
    aviso_simulado('Esta tela materializa uma decisão já tomada pelo comitê na reunião. A referência à reunião é '
                   'obrigatória.')  # fmt: skip

    with bloco():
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

        with ui.row().classes('w-full justify-end gap-2'):
            botao('Voltar', lambda: ui.navigate.to(f'/backoffice/propostas/{proposta_id}'), tipo='texto')
            botao('Materializar decisão', materializar, icone_nome='gavel')
