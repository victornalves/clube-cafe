import asyncio
import inspect
from collections.abc import Callable
from html import escape

from nicegui import ui

from app.domain.catalogos import MESES, MODALIDADES
from app.domain.estados import NOME_INTERNO, VISAO_MEMBRO, Estado
from app.domain.formatos import formatar_documento, formatar_inteiro, formatar_reais
from app.domain.models import Membro, ModalidadeLiquidacao, Registro, TipoPessoa
from app.services.erros import ErroDeNegocio

# Visão do membro → classe do selo no styleguide (cc-selo.*)
CLASSE_SELO = {
    'Rascunho': 'rascunho',
    'Aguardando assinaturas': 'aguardando',
    'Assinado': 'assinado',
    'Registrado': 'registrado',
    'Entregue': 'entregue',
    'Pago': 'pago',
    'Liquidado': 'liquidado',
    'Distratado': 'distratado',
    'Em ocorrência': 'ocorrencia',
    'Cancelado': 'cancelado',
}


def icone(nome: str, classes: str = '') -> str:
    """Ícone Material em HTML, para usar dentro de ui.html."""
    return f'<i class="q-icon notranslate material-icons cc-icone {classes}" aria-hidden="true">{nome}</i>'


def selo_estado(estado: Estado, interno: bool = False, texto: str | None = None):
    """`texto` troca o rótulo (o selo personalizado da parte); a cor continua a do estado."""
    visao = VISAO_MEMBRO[estado]
    texto = texto or (NOME_INTERNO[estado] if interno else visao)
    classe = CLASSE_SELO.get(texto, CLASSE_SELO.get(visao, 'rascunho'))
    ui.html(f'<span class="cc-selo {classe}">{escape(texto)}</span>')


def chip(texto: str, tom: str = '', icone_nome: str | None = None):
    ui.html(f'<span class="cc-chip {tom}">{icone(icone_nome) if icone_nome else ""}{escape(texto)}</span>')


def notificar_erros(fn: Callable[[], None]) -> bool:
    """Roda a ação e mostra o erro de negócio, se houver. Devolve True se deu certo."""
    try:
        fn()
    except ErroDeNegocio as erro:
        ui.notify(str(erro), type='negative', multi_line=True, position='top')
        return False
    return True


async def com_carregando(botao: ui.button, fn: Callable):
    """Estado de carregando (A): o botão gira e fica travado enquanto a ação roda; nada de duplo clique."""
    if botao.props.get('loading'):
        return
    botao.props('loading')
    botao.disable()
    await asyncio.sleep(0.05)  # deixa o navegador ver o spinner antes do trabalho síncrono
    try:
        resultado = fn()
        if inspect.isawaitable(resultado):
            await resultado
    finally:
        if not botao.is_deleted:
            botao.props(remove='loading')
            botao.enable()


ESTILO_BOTAO = {
    'primario': 'unelevated no-caps color=primary',
    'secundario': 'outline no-caps color=primary',
    'texto': 'flat no-caps color=primary',
    'perigo': 'unelevated no-caps color=negative',
    'perigo-texto': 'flat no-caps color=negative',
    'claro': 'unelevated no-caps color=white text-color=primary',
}


def botao(
    texto: str,
    acao: Callable | None = None,
    *,
    tipo: str = 'primario',
    icone_nome: str | None = None,
    compacto: bool = False,
    largo: bool = False,
) -> ui.button:
    """Botão do styleguide; com `acao`, mostra o carregando enquanto ela roda."""
    b = ui.button(texto, icon=icone_nome).props(ESTILO_BOTAO[tipo] + (' dense' if compacto else ''))
    b.classes('cc-largo' if largo else 'self-start')
    if acao is not None:
        b.on_click(lambda: com_carregando(b, acao))
    return b


def cabecalho(titulo: str, subtitulo: str | None = None, trilha: list[tuple[str, str | None]] | None = None):
    """Cabeçalho de página: trilha (migalhas), h1 e subtítulo. Devolve a área de ações à direita."""
    if trilha:
        partes = []
        for i, (rotulo, link) in enumerate(trilha):
            if i:
                partes.append(icone('chevron_right'))
            partes.append(f'<a href="{link}">{escape(rotulo)}</a>' if link else f'<span>{escape(rotulo)}</span>')
        ui.html(f'<nav class="cc-trilha" aria-label="Você está em">{"".join(partes)}</nav>')
    with ui.element('header').classes('cc-cabecalho w-full'):
        with ui.element('div'):
            ui.html(f'<h1>{escape(titulo)}</h1>')
            if subtitulo:
                ui.html(f'<p class="cc-subtitulo">{escape(subtitulo)}</p>')
        acoes = ui.element('div').classes('cc-cabecalho-acoes')
    return acoes


def aviso(titulo: str | None, texto: str = '', tom: str = 'info', icone_nome: str | None = None):
    """Faixa de aviso do styleguide (info, sucesso, atencao, erro, simulado). Devolve o elemento, para ações."""
    padrao = {'info': 'info', 'sucesso': 'check_circle', 'atencao': 'schedule', 'erro': 'error', 'simulado': 'science'}
    caixa = ui.element('div').classes(f'cc-aviso {tom} w-full').props('role="status"')
    with caixa:
        ui.html(icone(icone_nome or padrao.get(tom, 'info')))
        with ui.element('div').classes('col'):
            if titulo:
                ui.html(f'<strong>{escape(titulo)}</strong>')
            if texto:
                ui.html(f'<span class="texto">{escape(texto)}</span>')
    return caixa


def indicador(rotulo: str, numero: str, detalhe: str | None = None, tom: str = '', link: str | None = None):
    tag = 'a' if link else 'div'
    href = f' href="{link}"' if link else ''
    ui.html(
        f'<{tag} class="cc-indicador"{href}><span class="rotulo">{escape(rotulo)}</span>'
        f'<span class="numero {tom}">{escape(numero)}</span>'
        + (f'<span class="detalhe">{escape(detalhe)}</span>' if detalhe else '')
        + f'</{tag}>'
    )


def acao(titulo: str, descricao: str, link: str, icone_nome: str = 'arrow_forward', destaque: bool = False,
         problema: bool = False):  # fmt: skip
    """Linha de ação clicável (o que fazer agora)."""
    classes = 'cc-acao' + (' destaque' if destaque else '') + (' problema' if problema else '')
    ui.html(
        f'<a class="{classes}" href="{link}">{icone(icone_nome, "lead")}'
        f'<span><strong>{escape(titulo)}</strong><span class="desc">{escape(descricao)}</span></span>'
        f'{icone("chevron_right", "seta")}</a>'
    ).classes('w-full')


def etapas(nomes: list[str], atual: int):
    """Indicador de etapas (1-based). As anteriores à atual aparecem como feitas."""
    itens = []
    for i, nome in enumerate(nomes, start=1):
        classe = 'feita' if i < atual else 'atual' if i == atual else ''
        corrente = ' aria-current="step"' if i == atual else ''
        itens.append(f'<li class="{classe}"{corrente}>{escape(nome)}</li>')
    ui.html(f'<ol class="cc-etapas">{"".join(itens)}</ol>').classes('w-full')


def vazio(texto: str):
    ui.html(f'<div class="cc-vazio">{escape(texto)}</div>').classes('w-full')


def rotulo_membro(m: Membro) -> str:
    return f'{m.nome} · {formatar_documento(m.documento)} · {m.cidade}/{m.uf}'


def local_membro(m: Membro) -> str:
    """Cidade/UF no Brasil; cidade e país para quem é do exterior."""
    return f'{m.cidade}/{m.uf}' if m.uf else f'{m.cidade}, {m.pais}'


def entrega_por_extenso(registro: Registro) -> str:
    if not registro.entrega_mes or not registro.entrega_ano:
        return '—'
    return f'{MESES[registro.entrega_mes - 1]} de {registro.entrega_ano}'.capitalize()


def resumo_objeto(registro: Registro) -> str:
    if not registro.sacas:
        return 'Objeto ainda não preenchido'
    return f'{formatar_inteiro(registro.sacas)} sacas'


def valor_total(registro: Registro) -> str:
    return f'R$ {formatar_reais(registro.valor_total)}' if registro.valor_total else '—'


def adiantamento(registro: Registro) -> str:
    if not registro.pagamento_adiantado:
        return 'Não'
    if registro.adiantamento_total:
        return f'Total, R$ {formatar_reais(registro.valor_adiantado)}'
    if registro.valor_adiantado:
        return f'Parcial, R$ {formatar_reais(registro.valor_adiantado)}'
    return 'Parcial, valor não informado'


def campo(rotulo: str, valor: str, numero: bool = False):
    with ui.element('div').classes('cc-leitura'):
        ui.label(rotulo).classes('cc-rotulo')
        ui.label(valor or '—').classes('cc-valor' + (' cc-num' if numero else ''))


def grade():
    """Grade de campos de leitura (a ficha do styleguide)."""
    return ui.element('div').classes('cc-grade-ficha')


def bloco(titulo: str | None = None, corrigir: Callable[[], None] | None = None, subtitulo: str | None = None):
    """Bloco de seção do styleguide, com o link "Corrigir" da revisão (tela 07)."""
    cartao = ui.element('section').classes('cc-bloco cc-pilha w-full')
    with cartao:
        if titulo or corrigir:
            with ui.element('div').classes('cc-bloco-topo w-full').style('margin-bottom:0'):
                ui.html(f'<h2>{escape(titulo or "")}</h2>')
                if corrigir:
                    ui.button('Corrigir', on_click=corrigir).props('flat dense no-caps color=primary')
        if subtitulo:
            ui.html(f'<p class="cc-valor-sub" style="margin:-8px 0 0">{escape(subtitulo)}</p>')
    return cartao


def parte(titulo: str, m: Membro | None):
    with ui.element('div').classes('cc-leitura'):
        ui.label(titulo).classes('cc-rotulo')
        if m is None:
            ui.label('Sem corretor neste contrato').classes('cc-valor text-grey-7')
            return
        ui.label(m.nome).classes('cc-valor text-weight-medium')
        ui.label(f'{formatar_documento(m.documento)} · {local_membro(m)}').classes('cc-valor-sub')
        if m.tipo_pessoa == TipoPessoa.PJ:
            assinam = ' e '.join(f'{v.usuario.nome}, {v.funcao.lower()}' for v in m.signatarios())
            ui.label(f'Assina{"m" if len(m.signatarios()) > 1 else ""}: {assinam or "ninguém cadastrado"}').classes(
                'cc-valor-sub'
            )


def detalhes_registro(registro: Registro, corrigir: Callable[[int], None] | None = None):
    with bloco('Partes', corrigir and (lambda: corrigir(1))), grade():
        parte('Vendedor (emitente da CPR)' if registro.com_cpr else 'Vendedor', registro.vendedor)
        parte('Comprador (credor)' if registro.com_cpr else 'Comprador', registro.comprador)
        if not registro.corretores:
            parte('Corretor', None)
        for m, lado in registro.corretores:
            parte(f'Corretor {lado}', m)
    with bloco('Objeto, preço e entrega', corrigir and (lambda: corrigir(2))), grade():
        campo('Registro', 'Na B3, com CPR' if registro.com_cpr else 'No Clube, sem CPR')
        campo(
            'Quantidade',
            f'{formatar_inteiro(registro.sacas)} sacas de 60 kg · {formatar_inteiro(registro.peso_kg)} kg'
            if registro.sacas
            else '',
        )
        campo('Preço por saca', f'R$ {formatar_reais(registro.preco_saca)}' if registro.preco_saca else '', True)
        campo('Valor total', valor_total(registro), True)
        campo('Liquidação', MODALIDADES[registro.modalidade.value][0])
        if registro.modalidade == ModalidadeLiquidacao.FISICA:
            campo('Região e armazém', f'{registro.regiao} · {registro.armazem}' if registro.armazem else '')
        campo('Prazo de entrega', entrega_por_extenso(registro))
        if registro.pagamento_adiantado:
            campo('Pagamento adiantado', adiantamento(registro))


def visualizar(titulo: str, imagens: list[str], baixar_url: str | None = None):
    """Mostra o documento na própria tela, página por página (imagens geradas no servidor), sem baixar."""
    with (
        ui.dialog().props('maximized') as dialogo,
        ui.card().classes('w-full h-full q-pa-none no-wrap').style('max-width:none; background: var(--neutro-claro)'),
    ):
        with (
            ui.row()
            .classes('w-full items-center no-wrap q-px-md q-py-sm')
            .style('border-bottom:1px solid var(--linha); background: var(--superficie)')
        ):
            ui.icon('description', color='primary')
            with ui.column().classes('col gap-0'):
                ui.label(titulo).classes('text-subtitle1 text-weight-bold ellipsis')
                ui.label(f'{len(imagens)} página{"s" if len(imagens) != 1 else ""}').classes('text-caption text-grey-7')
            if baixar_url:
                ui.button('Baixar', icon='download', on_click=lambda: ui.navigate.to(baixar_url, new_tab=True)).props(
                    'flat no-caps'
                )
            ui.button(icon='close', on_click=dialogo.close).props('flat round aria-label=Fechar')
        with ui.scroll_area().classes('w-full col'), ui.column().classes('w-full items-center gap-4 q-pa-md'):
            for i, url in enumerate(imagens, start=1):
                ui.image(url).classes('w-full').style(
                    'max-width: 900px; box-shadow: var(--sombra-bloco); background: #fff'
                ).props(f'alt="Página {i}" loading=lazy no-spinner')
    dialogo.open()
    return dialogo


def opcoes_cartao(opcoes: dict, atual, ao_escolher: Callable):
    """Escolha única em cartões (componente Opção do styleguide). `opcoes`: valor → rótulo ou (rótulo, descrição)."""
    with ui.element('div').classes('cc-opcoes w-full').props('role="radiogroup"'):
        for valor, rotulo in opcoes.items():
            titulo, texto = rotulo if isinstance(rotulo, tuple) else (rotulo, '')
            marcada = valor == atual
            cartao = ui.element('div').classes('cc-opcao' + (' marcada' if marcada else ''))
            cartao.props(f'role="radio" aria-checked="{str(marcada).lower()}" tabindex="0"')
            for evento in ('click', 'keydown.enter', 'keydown.space'):
                cartao.on(evento, lambda v=valor: ao_escolher(v))
            with cartao:
                ui.html(icone('radio_button_checked' if marcada else 'radio_button_unchecked'))
                ui.html(f'<div><strong>{escape(titulo)}</strong>' + (f'<span>{escape(texto)}</span>' if texto else '')
                        + '</div>')  # fmt: skip
