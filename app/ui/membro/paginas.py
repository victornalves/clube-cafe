from datetime import UTC, datetime
from html import escape

from nicegui import ui

from app.db import sessao
from app.domain.estados import VISAO_MEMBRO, Estado
from app.domain.formatos import formatar_documento, formatar_inteiro, formatar_reais
from app.domain.models import Membro, Papel, PerfilVinculo, Registro, TipoPessoa, Usuario
from app.services import comunicados, envelopes, inicio, membros, registros
from app.ui.componentes import (
    CLASSE_SELO,
    acao,
    bloco,
    botao,
    cabecalho,
    campo,
    chip,
    grade,
    icone,
    indicador,
    resumo_objeto,
    vazio,
)
from app.ui.publico.landing import landing
from app.ui.tema import operar_por, pagina

FILTROS = {
    'todos': 'Todos',
    'acao': 'Pedem minha ação',
    'assinatura': 'Em assinatura',
    'vigor': 'Em vigor',
    'encerrados': 'Encerrados',
    'rascunhos': 'Rascunhos',
}
ENCERRADOS = (Estado.LIQUIDADO, Estado.BAIXADO, Estado.DISTRATADO, Estado.CANCELADO)


def _contraparte(registro: Registro, eu: Membro) -> str:
    if eu.id in registro.corretor_ids():
        return f'{registro.vendedor.nome} → {registro.comprador.nome}'
    outro = registro.comprador if eu.id == registro.vendedor_id else registro.vendedor
    lado = 'Comprador' if outro is registro.comprador else 'Vendedor'
    return f'{lado}: {outro.nome}'


def _meu_papel(registro: Registro, eu: Membro) -> str:
    if eu.id == registro.vendedor_id:
        return 'Você vende'
    if eu.id == registro.comprador_id:
        return 'Você compra'
    return 'Você intermedeia'


def _hora(momento: datetime | None) -> str:
    if momento is None:
        return '—'
    local = momento.astimezone()
    hoje = datetime.now(UTC).astimezone().date()
    if local.date() == hoje:
        return f'hoje às {local:%H:%M}'
    return f'{local:%d/%m/%Y} às {local:%H:%M}'


def _chamada(r: Registro, eu: Membro, usuario: Usuario) -> tuple[str, str] | None:
    """A faixa de baixo do cartão: o que o registro espera desta pessoa."""
    if r.estado == Estado.RASCUNHO and r.autor_id == usuario.id:
        return 'neutra', 'Continuar preenchendo'
    if r.estado == Estado.AGUARDANDO_ASSINATURAS and envelopes.minha_pendente(envelopes.atual(r), eu.id, usuario.id):
        return '', 'Sua assinatura está pendente'
    if r.estado == Estado.JANELA_EXPIRADA and r.autor_id == usuario.id:
        return '', 'A janela de assinatura terminou: reabra ou cancele'
    return None


def cartao_registro(r: Registro, eu: Membro, usuario: Usuario):
    texto_selo = envelopes.situacao_para_o_membro(r, eu.id, usuario.id)
    classe = CLASSE_SELO.get(texto_selo, CLASSE_SELO.get(VISAO_MEMBRO[r.estado], 'rascunho'))
    valor = f'R$ {formatar_reais(r.valor_total)}' if r.valor_total else ''
    via = '' if r.estado == Estado.RASCUNHO else (' · com CPR, na B3' if r.com_cpr else ' · no Clube')
    chamada = _chamada(r, eu, usuario)
    faixa = f'<span class="chamada {chamada[0]}">{icone("arrow_forward")}{escape(chamada[1])}</span>' if chamada else ''
    ui.html(
        f'<a class="cc-cartao-registro" href="/registros/{r.id}">'
        f'<div><div class="topo"><span class="cc-num">{escape(r.numero or "Rascunho")}</span>'
        f'<span class="papel">{_meu_papel(r, eu)}{via}</span></div>'
        f'<div class="contraparte">{escape(_contraparte(r, eu))}</div>'
        f'<div class="resumo">{escape(resumo_objeto(r))} · atualizado {_hora(r.atualizado_em)}</div></div>'
        f'<div class="lado"><span class="cc-selo {classe}">{escape(texto_selo)}</span>'
        f'<span class="valor">{valor}</span></div>{faixa}</a>'
    ).classes('w-full')


def _visiveis(lista: list[Registro]) -> list[Registro]:
    # Rascunho descartado (cancelado antes de chegar às partes) sai da lista
    return [r for r in lista if not (r.estado == Estado.CANCELADO and r.enviado_as_partes_em is None)]


def _cronometro(expira_em: datetime):
    rotulo = ui.label().classes('cc-cronometro text-body2')

    def atualizar():
        resta = int((expira_em - datetime.now(UTC)).total_seconds())
        if resta <= 0:
            rotulo.text = 'janela encerrada'
            rotulo.classes(add='acabando')
            relogio.deactivate()
            return
        rotulo.text = f'{resta // 60:02d}:{resta % 60:02d} para assinar'
        if resta < 180:
            rotulo.classes(add='acabando')

    relogio = ui.timer(1.0, atualizar)
    atualizar()


def _saudacao() -> str:
    hora = datetime.now().hour
    return 'Bom dia' if hora < 12 else 'Boa tarde' if hora < 18 else 'Boa noite'


@pagina('/', Papel.MEMBRO, 'Início', anonimo=landing)
def tela_inicio(usuario: Usuario):
    with sessao() as s:
        vinculo = membros.vinculo_ativo(s, usuario)
        eu = vinculo.membro
        lista = _visiveis(registros.listar(s, usuario))
        pendentes = inicio.pendencias(s, usuario, lista)
        resumo = inicio.resumo(s, usuario, lista)
        avisos = comunicados.avisos_ativos(s, usuario, limite=4)
        notificacoes = comunicados.notificacoes(s, usuario, limite=5)
        nao_lidas = inicio.avisos_nao_lidos(s, usuario)
        empresas = inicio.empresas(s, usuario)
        anterior = s.get(Usuario, usuario.id).acesso_anterior_em

    primeiro_nome = usuario.nome.split()[0]
    sub = f'Operando por {eu.nome}' if eu.tipo_pessoa == TipoPessoa.PJ else 'Sua conta de membro'
    if anterior:
        sub += f' · seu acesso anterior foi {_hora(anterior)}'
    cabecalho(f'{_saudacao()}, {primeiro_nome}', sub)

    with ui.element('div').classes('cc-pilha larga'):
        if pendentes:
            n = len(pendentes)
            espera = f'{n} {"ação espera" if n == 1 else "ações esperam"} por você.'
            with bloco('Para você fazer agora', subtitulo=espera), ui.element('div').classes('cc-acoes-lista w-full'):
                for p in pendentes:
                    acao(p.titulo, p.detalhe, p.link, p.icone, destaque=p.urgente)
                    if p.expira_em:
                        with ui.row().classes('items-center gap-2 q-pl-md').style('margin-top:-4px'):
                            ui.icon('timer', size='18px').classes('text-accent')
                            _cronometro(p.expira_em)

        with ui.element('div').classes('cc-cta'):
            with ui.element('div').classes('col'):
                ui.html('<h2>Registrar um novo contrato</h2>')
                ui.html('<p>Partes, café, preço e entrega. Revise e envie para assinatura: leva poucos minutos.</p>')
            ui.button('Novo registro', icon='add', on_click=lambda: ui.navigate.to('/registros/novo')).props(
                'unelevated no-caps'
            )

        with ui.element('div').classes('cc-indicadores'):
            indicador('Em vigor', formatar_inteiro(resumo.em_vigor),
                      f'{resumo.pelo_clube} no Clube · {resumo.pela_b3} com CPR', link='/registros?filtro=vigor')  # fmt: skip
            indicador('Em assinatura', formatar_inteiro(resumo.em_assinatura), 'Esperando as partes',
                      tom='atencao' if resumo.em_assinatura else '', link='/registros?filtro=assinatura')  # fmt: skip
            indicador('Sacas em aberto', formatar_inteiro(resumo.sacas_em_aberto), 'Ainda não liquidadas')
            indicador('Valor em aberto', f'R$ {formatar_reais(resumo.valor_em_aberto)}', 'Dos contratos em vigor')
            indicador('Liquidados no ano', formatar_inteiro(resumo.liquidados_no_ano), str(datetime.now().year))

        with ui.element('div').classes('grid grid-cols-1 lg:grid-cols-3 gap-5 w-full items-start'):
            with ui.element('div').classes('lg:col-span-2 cc-pilha'):
                with ui.element('div').classes('cc-pilha apertada'):
                    mais = f'<a href="/registros">Ver todos os {len(lista)} →</a>' if len(lista) > 5 else ''
                    ui.html(f'<h2 class="cc-secao-titulo">Meus registros recentes{mais}</h2>').classes('w-full')
                    if not lista:
                        with bloco():
                            vazio('Você ainda não tem registros. Comece pelo botão Novo registro.')
                    for r in lista[:5]:
                        cartao_registro(r, eu, usuario)
                if resumo.proximas_entregas:
                    with (
                        bloco('Próximas entregas', subtitulo='Contratos registrados, pelo mês de entrega.'),
                        ui.element('div').classes('cc-lista w-full'),
                    ):
                        for mes, sacas, n in resumo.proximas_entregas:
                            ui.html(
                                f'<div class="cc-lista-item"><div><div class="titulo">{escape(mes)}</div>'
                                f'<div class="sub">{n} contrato{"s" if n > 1 else ""}</div></div>'
                                f'<div class="fim cc-num">{formatar_inteiro(sacas)} sacas</div></div>'
                            )
            with ui.element('div').classes('cc-pilha'):
                _avisos_do_clube(usuario, avisos)
                with bloco('Notificações'):
                    if not notificacoes:
                        vazio('Nenhuma notificação por enquanto.')
                    with ui.element('div').classes('cc-lista w-full'):
                        for n in notificacoes:
                            classe = 'cc-lista-item' + ('' if n.lido_em else ' nao-lido')
                            ui.html(
                                f'<a class="{classe}" href="/notificacoes?abrir={n.id}"><div style="min-width:0">'
                                f'<div class="titulo">{escape(n.assunto)}</div>'
                                f'<div class="sub">{_hora(n.criado_em)}</div></div></a>'
                            )
                    ui.link(f'Ver todas{f" · {nao_lidas} não lidas" if nao_lidas else ""} →', '/notificacoes').classes(
                        'text-primary text-body2'
                    )
                _minhas_empresas(empresas, vinculo.id)


def _avisos_do_clube(usuario: Usuario, avisos: list[comunicados.AvisoLido]):
    with bloco('Avisos do Clube'):
        if not avisos:
            vazio('Nenhum aviso do Clube agora.')
        for item in avisos:
            a = item.aviso
            caixa = ui.expansion(a.titulo, caption=f'{a.publicado_em.astimezone():%d/%m/%Y}'
                                 + (' · importante' if a.importante else '') + ('' if item.lido else ' · novo'),
                                 icon='campaign' if a.importante else 'info').classes('w-full')  # fmt: skip
            caixa.props('dense header-class="q-px-none"')
            with caixa:
                ui.label(a.texto).classes('text-body2').style('white-space: pre-line')

            def ao_abrir(e, aviso_id=a.id, lido=item.lido):
                if e.value and not lido:
                    with sessao() as s:
                        comunicados.marcar_aviso_lido(s, usuario, aviso_id)

            caixa.on_value_change(ao_abrir)


def _minhas_empresas(empresas, atual_id: int):
    with bloco('Por quem você opera'):
        with ui.element('div').classes('cc-lista w-full'):
            for v in empresas:
                perfil = 'Administrador' if v.perfil == PerfilVinculo.ADMINISTRADOR else 'Usuário'
                with ui.element('div').classes('cc-lista-item'):
                    with ui.element('div').style('min-width:0'):
                        ui.label(v.membro.nome).classes('titulo')
                        ui.label(f'{v.funcao} · {perfil}{" · assina" if v.assina else ""}').classes('sub')
                    with ui.element('div').classes('fim'):
                        if v.id == atual_id:
                            chip('Agora', 'verde')
                        else:
                            botao('Operar por', lambda m=v.membro_id: operar_por(m), tipo='texto', compacto=True)
        ui.link('Minha conta →', '/conta').classes('text-primary text-body2')


@pagina('/registros', Papel.MEMBRO, 'Meus registros')
def meus_registros(usuario: Usuario, filtro: str = 'todos', busca: str = ''):
    with sessao() as s:
        eu = membros.do_usuario(s, usuario)
        lista = _visiveis(registros.listar(s, usuario))
        acao_ids = {int(p.link.split('/')[2]) for p in inicio.pendencias(s, usuario, lista)}

    acoes = cabecalho('Meus registros', 'Contratos em que você é parte, do mais recente ao mais antigo.')
    with acoes:
        botao('Novo registro', lambda: ui.navigate.to('/registros/novo'), icone_nome='add')

    def passa(r: Registro, f: str) -> bool:
        return {
            'todos': True,
            'acao': r.id in acao_ids,
            'assinatura': r.estado in inicio.EM_ASSINATURA,
            'vigor': r.estado in inicio.EM_VIGOR,
            'encerrados': r.estado in ENCERRADOS,
            'rascunhos': r.estado == Estado.RASCUNHO,
        }[f]

    estado = {'filtro': filtro if filtro in FILTROS else 'todos', 'busca': busca}

    @ui.refreshable
    def filtros():
        with ui.row().classes('items-center gap-2 w-full'):
            for chave, rotulo in FILTROS.items():
                n = sum(passa(r, chave) for r in lista)
                ativo = chave == estado['filtro']
                b = ui.button(f'{rotulo} · {n}', on_click=lambda c=chave: escolher(c)).props(
                    f'no-caps rounded dense {"unelevated color=primary" if ativo else "outline color=dark"}'
                )
                b.props(f'aria-pressed={"true" if ativo else "false"}')

    @ui.refreshable
    def resultado():
        termo = estado['busca'].strip().lower()
        achados = [
            r for r in lista
            if passa(r, estado['filtro'])
            and (not termo or termo in f'{r.numero} {r.vendedor.nome} {r.comprador.nome}'.lower())
        ]  # fmt: skip
        if not achados:
            vazio('Nenhum registro com esse filtro.' if lista else 'Você ainda não tem registros.')
        for r in achados:
            cartao_registro(r, eu, usuario)

    def escolher(chave: str):
        estado['filtro'] = chave
        filtros.refresh()
        resultado.refresh()

    def buscar(e):
        estado['busca'] = e.value or ''
        resultado.refresh()

    with ui.element('div').classes('cc-pilha'):
        ui.input(placeholder='Buscar por número ou nome da contraparte', value=busca, on_change=buscar).props(
            'outlined dense clearable'
        ).classes('w-full').props('prepend-icon=search')
        filtros()
        with ui.element('div').classes('cc-pilha apertada'):
            resultado()


CANAL = {'email': ('E-mail', 'mail'), 'whatsapp': ('WhatsApp (simulado)', 'chat')}


@pagina('/notificacoes', Papel.MEMBRO, 'Notificações')
def tela_notificacoes(usuario: Usuario, abrir: int | None = None):
    acoes = cabecalho('Notificações', f'Tudo o que o Clube enviou para {usuario.email}. No MVP nada sai de fato: '
                      'a mensagem fica aqui e na caixa de e-mails simulada.')  # fmt: skip

    def todas():
        with sessao() as s:
            n = comunicados.marcar_todas_lidas(s, usuario)
        ui.notify(f'{n} marcada{"s" if n != 1 else ""} como lida{"s" if n != 1 else ""}.', type='positive')
        lista.refresh()

    with acoes:
        botao('Marcar todas como lidas', todas, tipo='secundario', icone_nome='done_all')

    def ler(email_id: int):
        with sessao() as s:
            n = comunicados.marcar_lida(s, usuario, email_id)
            assunto, corpo, link, rotulo, canal = n.assunto, n.corpo, n.link, n.rotulo_link, n.canal
            quando = _hora(n.criado_em)
        with ui.dialog() as dialogo, ui.card().classes('w-full'):
            ui.label(assunto).classes('text-subtitle1 text-weight-bold')
            ui.label(f'{CANAL.get(canal or "email", CANAL["email"])[0]} · {quando}').classes('text-caption text-grey-7')
            ui.label(corpo).classes('text-body2').style('white-space: pre-line')
            with ui.row().classes('w-full justify-end gap-2'):
                ui.button('Fechar', on_click=dialogo.close).props('flat no-caps')
                if link:
                    ui.button(rotulo or 'Abrir', on_click=lambda: ui.navigate.to(link)).props('unelevated no-caps')
        dialogo.on('hide', lista.refresh)
        dialogo.open()

    @ui.refreshable
    def lista():
        with sessao() as s:
            itens = comunicados.notificacoes(s, usuario)
        with bloco():
            if not itens:
                vazio('Nenhuma notificação por enquanto.')
            with ui.element('div').classes('cc-lista w-full'):
                for n in itens:
                    rotulo_canal, icone_canal = CANAL.get(n.canal or 'email', CANAL['email'])
                    with (
                        ui.element('div').classes('cc-lista-item cursor-pointer' + ('' if n.lido_em else ' nao-lido'))
                        .on('click', lambda i=n.id: ler(i))
                    ):  # fmt: skip
                        ui.icon(icone_canal).classes('text-grey-7')
                        with ui.element('div').style('min-width:0; flex:1'):
                            ui.label(n.assunto).classes('titulo')
                            ui.label(f'{rotulo_canal} · {_hora(n.criado_em)}').classes('sub')
                        ui.icon('chevron_right').classes('text-primary')

    lista()
    if abrir:
        ui.timer(0.1, lambda: ler(abrir), once=True)


@pagina('/conta', Papel.MEMBRO, 'Minha conta')
def minha_conta(usuario: Usuario):
    with sessao() as s:
        meu = membros.vinculo_ativo(s, usuario)
        eu = meu.membro
        pessoas = [(v.usuario.nome, v.funcao, v.assina, v.termos_aceitos_em) for v in eu.vinculos]
    cabecalho('Minha conta', 'Para alterar algum dado, fale com o backoffice.')
    with ui.element('div').classes('cc-pilha larga'):
        with bloco('Você'), grade():
            campo('Nome', usuario.nome)
            campo('CPF', formatar_documento(usuario.cpf or ''))
            campo('E-mail de acesso', usuario.email)
            campo(f'Por {eu.nome}', f'{meu.funcao}{"" if meu.assina else " · não assina"}')
        with bloco('Membro'), grade():
            campo('Nome ou razão social', eu.nome)
            campo('CPF ou CNPJ', formatar_documento(eu.documento))
            campo('Cidade', f'{eu.cidade}/{eu.uf}')
            campo('Membro desde', eu.membro_desde.strftime('%d/%m/%Y'))
        if eu.tipo_pessoa == TipoPessoa.PJ:
            with bloco('Pessoas da empresa', subtitulo='Quem assina pela empresa assina cada contrato e os termos.'):
                for nome, funcao, assina, termos in pessoas:
                    situacao = (
                        'Opera, não assina' if not assina
                        else 'Assina · termos aceitos' if termos else 'Assina · termos pendentes'
                    )  # fmt: skip
                    campo(f'{nome} · {funcao}', situacao)
