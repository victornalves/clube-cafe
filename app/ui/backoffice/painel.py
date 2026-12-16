"""Painel do backoffice (H), Configurações e Avisos aos membros (decisões de 15/12/2026)."""

from datetime import UTC, datetime
from html import escape

from nicegui import app, run, ui

from app.db import sessao
from app.domain.estados import NOME_INTERNO, Estado
from app.domain.formatos import formatar_inteiro, formatar_reais
from app.domain.models import Papel, Usuario
from app.services import comunicados, demonstracao, painel, parametros
from app.services.erros import ErroDeNegocio
from app.ui.componentes import (
    acao,
    aviso,
    bloco,
    botao,
    cabecalho,
    chip,
    indicador,
    notificar_erros,
    vazio,
)
from app.ui.tema import pagina


def _hora(momento: datetime) -> str:
    return momento.astimezone().strftime('%d/%m/%Y %H:%M')


@pagina('/backoffice', Papel.OPERADOR, 'Painel')
def tela_painel(operador: Usuario):
    with sessao() as s:
        p = painel.montar(s, operador)
        abertos = [
            (r.id, r.numero, r.vendedor.nome, r.comprador.nome, e.expira_em, sum(a.assinado_em is not None
             for a in e.assinaturas), len(e.assinaturas))
            for r, e in p.envelopes_abertos
        ]  # fmt: skip
    hoje = datetime.now().strftime('%d/%m/%Y')
    cabecalho('Painel', f'O que pede ação hoje e os números da operação do Clube · {hoje}')

    with ui.element('div').classes('cc-pilha larga'):
        with ui.element('div').classes('grid grid-cols-1 lg:grid-cols-3 gap-5 w-full items-start'):
            with bloco('Para agir hoje').classes('lg:col-span-2'):
                if not p.acoes:
                    vazio('Nada pendente. Bom trabalho.')
                with ui.element('div').classes('cc-acoes-lista w-full'):
                    for a in p.acoes:
                        acao(
                            a.titulo, a.detalhe, a.link, a.icone, problema=a.tom == 'erro', destaque=a.tom == 'atencao'
                        )
            with bloco('Assinaturas em andamento', subtitulo='Janelas abertas agora.'):
                if not abertos:
                    vazio('Nenhuma janela de assinatura aberta.')
                with ui.element('div').classes('cc-lista w-full'):
                    for rid, numero, vendedor, comprador, expira, feitas, total in abertos:
                        resta = max(0, int((expira - datetime.now(UTC)).total_seconds() // 60))
                        ui.html(
                            f'<a class="cc-lista-item" href="/backoffice/registros/{rid}"><div style="min-width:0">'
                            f'<div class="titulo">{escape(numero)}</div>'
                            f'<div class="sub">{escape(vendedor)} → {escape(comprador)}</div></div>'
                            f'<div class="fim"><div class="cc-num">{feitas}/{total}</div>'
                            f'<div class="sub">{resta} min</div></div></a>'
                        )

        ui.html('<h2 class="cc-bloco-titulo" style="margin-top:8px">Registros</h2>')
        with ui.element('div').classes('cc-indicadores'):
            indicador('Registrados no mês', formatar_inteiro(p.contratos_mes),
                      f'{formatar_inteiro(p.sacas_mes)} sacas · R$ {formatar_reais(p.valor_mes)}')  # fmt: skip
            indicador('Registrados no ano', formatar_inteiro(p.contratos_ano),
                      f'{formatar_inteiro(p.sacas_ano)} sacas · R$ {formatar_reais(p.valor_ano)}')  # fmt: skip
            indicador('Em vigor', formatar_inteiro(p.vigentes), f'{formatar_inteiro(p.sacas_vigentes)} sacas a liquidar',
                      link='/backoffice/registros')  # fmt: skip
            total = p.pela_b3 + p.pelo_clube
            indicador('Com CPR, na B3', formatar_inteiro(p.pela_b3),
                      f'{round(100 * p.pela_b3 / total) if total else 0}% dos registrados · {p.pelo_clube} só no Clube')  # fmt: skip
            indicador('Tempo médio de assinatura',
                      _duracao(p.assinatura_minutos) if p.assinatura_minutos is not None else '—',
                      f'{p.janelas_expiradas_pct:.0f}% das janelas expiraram' if p.janelas_expiradas_pct is not None
                      else 'Sem envelopes concluídos',
                      tom='atencao' if (p.janelas_expiradas_pct or 0) > 20 else '')  # fmt: skip

        with ui.element('div').classes('grid grid-cols-1 lg:grid-cols-3 gap-5 w-full items-start'):
            with bloco('Registrados por mês', subtitulo='Últimos 12 meses.').classes('lg:col-span-2'):
                ui.echart({
                    'grid': {'left': 32, 'right': 8, 'top': 32, 'bottom': 28},
                    'legend': {'top': 0, 'left': 0, 'textStyle': {'fontFamily': 'Source Sans 3', 'fontSize': 14}},
                    'tooltip': {'trigger': 'axis'},
                    'xAxis': {'type': 'category', 'data': [m for m, _, _ in p.por_mes],
                              'axisLabel': {'fontFamily': 'Source Sans 3'}},
                    'yAxis': {'type': 'value', 'minInterval': 1, 'splitLine': {'lineStyle': {'color': '#E6DFD3'}}},
                    'series': [
                        {'name': 'Com CPR, na B3', 'type': 'bar', 'stack': 't', 'data': [b for _, b, _ in p.por_mes],
                         'itemStyle': {'color': '#2F5A1E'}},
                        {'name': 'Só no Clube', 'type': 'bar', 'stack': 't', 'data': [c for _, _, c in p.por_mes],
                         'itemStyle': {'color': '#B86B12'}},
                    ],
                }).classes('w-full h-64')  # fmt: skip
            with bloco('Situação dos registros'), ui.element('div').classes('cc-lista w-full'):
                for estado in Estado:
                    n = p.por_situacao.get(estado.value, 0)
                    if n:
                        ui.html(
                            f'<a class="cc-lista-item" href="/backoffice/registros?situacao={estado.value}">'
                            f'<div class="titulo" style="font-weight:400">{escape(NOME_INTERNO[estado])}</div>'
                            f'<div class="fim cc-num">{n}</div></a>'
                        )

        ui.html('<h2 class="cc-bloco-titulo" style="margin-top:8px">Membros e adesão</h2>')
        with ui.element('div').classes('cc-indicadores'):
            indicador('Membros ativos', formatar_inteiro(p.membros_ativos), f'{p.pessoas} pessoas com acesso',
                      link='/backoffice/membros')  # fmt: skip
            indicador('Podem vender', formatar_inteiro(p.vendedores), f'{p.emitem_cpr} emitem CPR')
            for rotulo, n in p.funil[:3]:
                indicador(rotulo, formatar_inteiro(n), 'Propostas de adesão', tom='atencao' if n and 'fila' in rotulo
                          else '', link='/backoffice/propostas')  # fmt: skip


def _duracao(minutos: float) -> str:
    if minutos < 60:
        return f'{minutos:.0f} min'
    if minutos < 60 * 48:
        return f'{minutos / 60:.1f} h'.replace('.', ',')
    return f'{minutos / 60 / 24:.0f} dias'


@pagina('/backoffice/configuracoes', Papel.OPERADOR, 'Configurações')
def tela_configuracoes(operador: Usuario):
    with sessao() as s:
        atual = parametros.obter(s)
        valores = (atual.janela_assinatura_minutos, atual.pagamento_adiantado, atual.dados_de_teste)
        alterado = (atual.atualizado_em, atual.atualizado_por.nome if atual.atualizado_por_id else None)
    cabecalho('Configurações', 'Regras do Clube que o backoffice muda sem nova versão do sistema. Toda alteração '
              'fica na auditoria.')  # fmt: skip
    with ui.element('div').classes('cc-pilha larga'):
        with bloco('Assinatura', subtitulo='Quanto tempo as partes têm para assinar depois que o envelope abre.'):
            janela = ui.number('Janela de assinatura (minutos)', value=valores[0], min=parametros.JANELA_MINIMA,
                               max=parametros.JANELA_MAXIMA, step=5, format='%d').props('outlined')  # fmt: skip
            janela.classes('w-64')
            ui.label(f'De {parametros.JANELA_MINIMA} a {parametros.JANELA_MAXIMA} minutos. Vale para envelopes '
                     'abertos daqui em diante.').classes('text-body2 text-grey-8')  # fmt: skip
        with bloco('Registro'):
            adiantado = ui.switch('Mostrar "pagamento adiantado" no novo registro', value=valores[1])
            ui.label('Desligado desde 15/12/2026: o campo some do registro e é ignorado.').classes(
                'text-body2 text-grey-8'
            )
        with bloco('Demonstração'):
            teste = ui.switch('Botões de preencher com dados de teste (adesão, novo registro)', value=valores[2])
            ui.label('Em produção, só aparecem se o ambiente também permitir a demonstração.').classes(
                'text-body2 text-grey-8'
            )

        def salvar():
            def gravar():
                with sessao() as s:
                    parametros.salvar(s, operador, parametros.DadosParametros(int(janela.value or 0), adiantado.value,
                                                                                teste.value))  # fmt: skip

            if notificar_erros(gravar):
                ui.notify('Configurações salvas.', type='positive')

        with ui.row().classes('items-center gap-4'):
            botao('Salvar configurações', salvar, icone_nome='save')
            if alterado[0]:
                ui.label(f'Última alteração em {_hora(alterado[0])} por {alterado[1]}.').classes(
                    'text-body2 text-grey-7'
                )

        if demonstracao.disponivel():
            with bloco('Base de demonstração', subtitulo='Para apresentar: volta tudo ao roteiro do README.'):
                aviso(
                    'Apaga todos os dados',
                    'Registros, propostas, membros, e-mails, relatórios e a auditoria somem, e os cenários de '
                    'demonstração são montados de novo, com as janelas de assinatura começando agora. Leva alguns '
                    'segundos; depois você entra de novo.',
                    tom='erro',
                )
                botao('Refazer a base de demonstração', lambda: dialogo_refazer(operador), tipo='perigo',
                      icone_nome='restart_alt')  # fmt: skip


def dialogo_refazer(operador: Usuario):
    with ui.dialog() as dialogo, ui.card().classes('w-full cc-pilha').style('max-width: 520px'):
        ui.label('Refazer a base de demonstração').classes('text-h6')
        ui.label('Tudo o que existe hoje será apagado, sem volta. Para confirmar, digite '
                 f'{demonstracao.CONFIRMACAO}.').classes('text-body2')  # fmt: skip
        confirmacao = ui.input(f'Digite {demonstracao.CONFIRMACAO}').props('outlined autofocus').classes('w-full')

        async def refazer():
            try:
                registros, propostas = await run.io_bound(demonstracao.refazer, operador, confirmacao.value)
            except ErroDeNegocio as e:
                ui.notify(str(e), type='negative')
                return
            app.storage.user.clear()
            ui.navigate.to(f'/login?base=refeita&registros={registros}&propostas={propostas}')

        with ui.row().classes('w-full justify-end gap-2'):
            botao('Voltar', dialogo.close, tipo='texto')
            botao('Apagar e refazer', refazer, tipo='perigo', icone_nome='restart_alt')
    dialogo.open()


@pagina('/backoffice/avisos', Papel.OPERADOR, 'Avisos aos membros')
def tela_avisos(operador: Usuario):
    cabecalho('Avisos aos membros', 'O aviso aparece no Início de todos os membros até ser retirado. Os importantes '
              'ficam no topo.')  # fmt: skip

    @ui.refreshable
    def lista():
        with sessao() as s:
            avisos = [(a, comunicados.leituras(s, a.id)) for a in comunicados.listar_avisos(s, operador)]
        with bloco('Publicados'):
            if not avisos:
                vazio('Nenhum aviso publicado.')
            with ui.element('div').classes('cc-lista w-full'):
                for a, lidos in avisos:
                    with ui.element('div').classes('cc-lista-item items-start'):
                        with ui.element('div').style('min-width:0; flex:1'):
                            with ui.row().classes('items-center gap-2'):
                                ui.label(a.titulo).classes('titulo')
                                if a.importante:
                                    chip('Importante', 'caramelo')
                                if a.retirado_em:
                                    chip('Retirado', '')
                            ui.label(a.texto).classes('text-body2').style('white-space: pre-line')
                            ui.label(f'Publicado em {_hora(a.publicado_em)} por {a.publicado_por.nome} · '
                                     f'{lidos} leitura{"s" if lidos != 1 else ""}').classes('sub')  # fmt: skip
                        if not a.retirado_em:
                            botao('Retirar', lambda i=a.id: retirar(i), tipo='perigo-texto', compacto=True)

    def retirar(aviso_id: int):
        def gravar():
            with sessao() as s:
                comunicados.retirar(s, operador, aviso_id)

        if notificar_erros(gravar):
            ui.notify('Aviso retirado.', type='positive')
            lista.refresh()

    with ui.element('div').classes('cc-pilha larga'):
        with bloco('Novo aviso'):
            titulo = ui.input('Título').props('outlined maxlength=150 counter').classes('w-full')
            texto = ui.textarea('Texto').props('outlined maxlength=3000 counter autogrow').classes('w-full')
            importante = ui.checkbox('Importante (fica no topo, com destaque)')

            def publicar():
                def gravar():
                    with sessao() as s:
                        comunicados.publicar(s, operador, titulo.value, texto.value, importante.value)

                if notificar_erros(gravar):
                    ui.notify('Aviso publicado.', type='positive')
                    titulo.value = texto.value = ''
                    importante.value = False
                    lista.refresh()

            botao('Publicar aviso', publicar, icone_nome='campaign')
        lista()
