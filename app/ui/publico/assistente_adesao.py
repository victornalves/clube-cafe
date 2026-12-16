"""Proposta de adesão em etapas (C, 15/12/2026): uma coisa por vez, salvo no navegador a cada mudança.

Os textos ficam em app.storage.user (o rascunho sobrevive a fechar a aba); os anexos ficam só na memória da página,
porque um arquivo de até 10 MB não cabe no armazenamento do navegador. A validação é a do serviço (adesao._validar),
com cada mensagem levada à etapa em que o campo está.
"""

import random
from copy import deepcopy
from html import escape

from nicegui import app, events, ui

from app.db import sessao
from app.domain.catalogos import ATUACOES
from app.domain.formatos import formatar_documento
from app.domain.models import TipoPessoa
from app.services import adesao, parametros
from app.services.adesao import (
    DOCUMENTOS_ACEITE,
    Arquivo,
    DadosProponente,
    DadosProposta,
    DadosRepresentante,
    DocumentoDeMembroAtivo,
)
from app.services.erros import ErroDeNegocio
from app.ui.componentes import bloco, botao, campo, etapas, grade, icone
from app.ui.tema import aviso_simulado, titulo_pagina

CHAVE = 'rascunho_adesao'
ETAPAS = {
    'quem': 'Quem é você',
    'contato': 'Contato e local',
    'assinam': 'Quem assina',
    'proponentes': 'Proponentes',
    'documentos': 'Documentos',
    'revisao': 'Revisão e termos',
}
UFS = ['AC', 'AL', 'AP', 'AM', 'BA', 'CE', 'DF', 'ES', 'GO', 'MA', 'MT', 'MS', 'MG', 'PA', 'PB', 'PR',
       'PE', 'PI', 'RJ', 'RN', 'RS', 'RO', 'RR', 'SC', 'SP', 'SE', 'TO']  # fmt: skip
PAISES = ['Brasil', 'Alemanha', 'Argentina', 'Bélgica', 'Canadá', 'Colômbia', 'Espanha', 'Estados Unidos', 'França',
          'Itália', 'Japão', 'Países Baixos', 'Portugal', 'Reino Unido', 'Suíça']  # fmt: skip
ACEITOS = '.pdf,.jpg,.jpeg,.png'
DEZ_MB = 10 * 1024 * 1024


def _vazio() -> dict:
    return {
        'etapa': 'quem', 'quem': 'eu', 'corretor_nome': '', 'corretor_email': '', 'tipo': 'pf', 'nome': '',
        'documento': '', 'atuacoes': ['produtor'], 'email': '', 'telefone': '', 'pais': 'Brasil', 'cidade': '',
        'uf': 'MG', 'representantes': [_pessoa()], 'proponentes': [_proponente(), _proponente()],
    }  # fmt: skip


def _pessoa() -> dict:
    return {'nome': '', 'cpf': '', 'email': '', 'funcao': ''}


def _proponente() -> dict:
    return {'nome': '', 'email': '', 'telefone': ''}


def etapa_do_erro(mensagem: str) -> str:
    """Em que etapa o candidato corrige cada mensagem de adesao._validar."""
    m = mensagem.lower()
    if 'aceite os termos' in m:
        return 'revisao'
    if 'proponente' in m:
        return 'proponentes'
    if 'quem assina' in m:
        return 'assinam'
    if any(t in m for t in ('país', 'município', 'estado', 'e-mail do candidato', 'telefone do candidato')):
        return 'contato'
    if any(t in m for t in ('cpf', 'cnpj', 'atuação', 'razão social', 'corretor')):
        return 'quem'
    return 'documentos'


# ---------- Dados de teste ----------
NOMES = ['Ana', 'Bruno', 'Carla', 'Diego', 'Elisa', 'Fábio', 'Gabriela', 'Heitor', 'Inês', 'João', 'Lívia', 'Mário',
         'Nina', 'Otávio', 'Paula', 'Rafael', 'Sílvia', 'Tiago', 'Vera']  # fmt: skip
SOBRENOMES = ['Andrade', 'Barbosa', 'Carvalho', 'Duarte', 'Esteves', 'Ferraz', 'Gouveia', 'Lacerda', 'Machado',
              'Nogueira', 'Prado', 'Queiroz', 'Rezende', 'Siqueira', 'Toledo', 'Vilela']  # fmt: skip
EMPRESAS = ['Fazenda Boa Vista', 'Café Serra Alta', 'Torrefação Vale Verde', 'Cooperativa dos Cafeicultores do Cerrado',
            'Exportadora Rio Claro', 'Armazém do Grão']  # fmt: skip
CIDADES = [('Varginha', 'MG'), ('Patrocínio', 'MG'), ('Franca', 'SP'), ('Vitória da Conquista', 'BA'),
           ('Três Pontas', 'MG'), ('Venda Nova do Imigrante', 'ES'), ('Londrina', 'PR')]  # fmt: skip


def _dv(numeros: list[int], pesos: list[int]) -> int:
    resto = sum(n * p for n, p in zip(numeros, pesos, strict=True)) % 11
    return 0 if resto < 2 else 11 - resto


def cpf_aleatorio() -> str:
    n = [random.randint(0, 9) for _ in range(9)]
    while len(set(n)) == 1:
        n = [random.randint(0, 9) for _ in range(9)]
    n.append(_dv(n, list(range(10, 1, -1))))
    n.append(_dv(n, list(range(11, 1, -1))))
    return formatar_documento(''.join(map(str, n)))


def cnpj_aleatorio() -> str:
    n = [random.randint(0, 9) for _ in range(8)] + [0, 0, 0, 1]
    n.append(_dv(n, [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]))
    n.append(_dv(n, [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]))
    return formatar_documento(''.join(map(str, n)))


def _nome() -> str:
    return ' '.join([random.choice(NOMES), *random.sample(SOBRENOMES, 2)])


def _email(nome: str) -> str:
    base = nome.lower().split()[0].translate(str.maketrans('áâãéêíóôõúç', 'aaaeeiooouc'))
    return f'{base}.{random.randint(100, 9999)}@teste.demo'


def _telefone() -> str:
    return f'(35) 9{random.randint(1000, 9999)}-{random.randint(1000, 9999)}'


def dados_de_teste(tipo: str) -> dict:
    d = _vazio()
    cidade, uf = random.choice(CIDADES)
    if tipo == 'pj':
        empresa = random.choice(EMPRESAS)
        nome = empresa if empresa.startswith('Cooperativa') else f'{empresa} Ltda'
    else:
        nome = _nome()
    d.update(
        tipo=tipo, nome=nome, documento=cnpj_aleatorio() if tipo == 'pj' else cpf_aleatorio(),
        atuacoes=random.sample(['produtor', 'cooperativa', 'comerciante', 'industrial'], k=random.randint(1, 2)),
        email=_email('contato' if tipo == 'pj' else nome), telefone=_telefone(), cidade=cidade, uf=uf,
    )  # fmt: skip
    if tipo == 'pj':
        socios = [_nome() for _ in range(random.randint(1, 2))]
        d['representantes'] = [
            {'nome': s, 'cpf': cpf_aleatorio(), 'email': _email(s), 'funcao': f}
            for s, f in zip(socios, ['Sócio-administrador', 'Diretor comercial'], strict=False)
        ]
    d['proponentes'] = [{'nome': (n := _nome()), 'email': _email(n), 'telefone': _telefone()} for _ in range(2)]
    return d


def carta_de_teste(nome: str) -> Arquivo:
    from weasyprint import HTML

    pdf = HTML(string=f'<h1>Carta de recomendação</h1><p>Recomendo o candidato ao Clube do Café.</p><p>{nome}</p>'
               '<p><em>Documento de teste.</em></p>').write_pdf()  # fmt: skip
    return Arquivo(f'carta-{nome.split()[0].lower()}.pdf', 'application/pdf', pdf)


# ---------- Tela ----------
def assistente(conteudo, enviada):
    """Monta o assistente dentro de `conteudo`. `enviada(resumo)` desenha a tela de proposta enviada."""
    d = {**_vazio(), **deepcopy(app.storage.user.get(CHAVE) or {})}
    arquivos = {'cartas': [None, None], 'documentos': []}
    erros: dict[str, list[str]] = {}
    with sessao() as s:
        com_teste = parametros.dados_de_teste(s)

    def lista_etapas() -> list[str]:
        return [e for e in ETAPAS if e != 'assinam' or d['tipo'] == 'pj']

    def salvar_rascunho():
        app.storage.user[CHAVE] = deepcopy(d)

    def ir(etapa: str):
        d['etapa'] = etapa
        salvar_rascunho()
        tela.refresh()
        ui.run_javascript('window.scrollTo(0, 0)')

    def dados() -> DadosProposta:
        pj = d['tipo'] == 'pj'
        corretor = d['quem'] == 'corretor'
        return DadosProposta(
            nome=d['nome'] or '', documento=d['documento'] or '', atuacoes=list(d['atuacoes'] or []),
            email=d['email'] or '', telefone=d['telefone'] or '', cidade=d['cidade'] or '', uf=d['uf'] or '',
            pais=d['pais'] or '', tipo_pessoa=TipoPessoa.PJ if pj else TipoPessoa.PF, aceite_termos=d.get('aceite', False),
            representantes=[DadosRepresentante(r['nome'] or '', r['cpf'] or '', r['email'] or '', r['funcao'] or '')
                            for r in d['representantes']] if pj else [],
            corretor_nome=d['corretor_nome'] if corretor else None,
            corretor_email=(d['corretor_email'] or '') if corretor else None,
            proponentes=[DadosProponente(p['nome'] or '', p['email'] or '', p['telefone'] or '', arquivos['cartas'][i])
                         for i, p in enumerate(d['proponentes'])],
            documentos=arquivos['documentos'],
        )  # fmt: skip

    def erros_da_etapa(etapa: str) -> list[str]:
        return [m for m in adesao._validar(dados()) if etapa_do_erro(m) == etapa]

    def avancar():
        atual = d['etapa']
        problemas = erros_da_etapa(atual)
        if problemas:
            erros[atual] = problemas
            tela.refresh()
            return
        erros.pop(atual, None)
        ordem = lista_etapas()
        ir(ordem[ordem.index(atual) + 1])

    def voltar():
        ordem = lista_etapas()
        ir(ordem[max(0, ordem.index(d['etapa']) - 1)])

    def preencher_teste():
        tipo = d['tipo']
        d.clear()
        d.update(dados_de_teste(tipo))
        arquivos['cartas'] = [carta_de_teste(p['nome']) for p in d['proponentes']]
        erros.clear()
        ir('revisao')
        ui.notify('Proposta preenchida com dados de teste, inclusive as cartas. Revise e envie.', type='info')

    def recomecar():
        d.clear()
        d.update(_vazio())
        arquivos['cartas'], arquivos['documentos'] = [None, None], []
        erros.clear()
        app.storage.user.pop(CHAVE, None)
        ir('quem')

    def enviar():
        resultado = {}
        try:
            with sessao() as s:
                resultado['proposta'] = adesao.enviar_proposta(s, dados())
                resumo = _resumo_enviada(resultado['proposta'])
        except DocumentoDeMembroAtivo:
            ui.notify('Para continuar, entre com a sua conta.', type='info', position='top')
            ui.navigate.to('/login')
            return
        except ErroDeNegocio as erro:
            todas = adesao._validar(dados())
            if not todas:
                ui.notify(str(erro), type='negative', multi_line=True, position='top')
                return
            for m in todas:
                erros.setdefault(etapa_do_erro(m), []).append(m)
            primeira = next(e for e in lista_etapas() if e in erros)
            ui.notify('Falta corrigir algumas informações. Levamos você até lá.', type='warning', position='top')
            ir(primeira)
            return
        app.storage.user.pop(CHAVE, None)
        conteudo.clear()
        with conteudo:
            enviada(resumo)
        ui.run_javascript('window.scrollTo(0, 0)')

    def auto(elemento, chave: str, alvo: dict | None = None):
        """Liga o campo ao rascunho e salva a cada mudança."""
        elemento.bind_value(alvo if alvo is not None else d, chave)
        elemento.on_value_change(lambda _: salvar_rascunho())
        return elemento

    @ui.refreshable
    def tela():
        ordem = lista_etapas()
        if d['etapa'] not in ordem:
            d['etapa'] = ordem[0]
        atual = d['etapa']
        n = ordem.index(atual) + 1
        etapas([ETAPAS[e] for e in ordem], n)
        ui.label(f'Etapa {n} de {len(ordem)} · {ETAPAS[atual]}').classes('text-body2 text-grey-8 lt-sm')
        if erros.get(atual):
            itens = ''.join(f'<li>{escape(m)}</li>' for m in erros[atual])
            ui.html(
                f'<div class="cc-aviso erro" role="alert">{icone("error")}<div><strong>Confira antes de '
                f'continuar</strong><ul style="margin:4px 0 0; padding-left:20px; color:var(--tinta)">{itens}'
                '</ul></div></div>'
            ).classes('w-full')
        {
            'quem': etapa_quem, 'contato': etapa_contato, 'assinam': etapa_assinam,
            'proponentes': etapa_proponentes, 'documentos': etapa_documentos, 'revisao': etapa_revisao,
        }[atual]()  # fmt: skip
        with ui.row().classes('w-full items-center justify-between q-mt-sm'):
            if n > 1:
                botao('Voltar', voltar, tipo='texto', icone_nome='arrow_back')
            else:
                ui.element('span')
            if atual != 'revisao':
                botao('Continuar', avancar, icone_nome='arrow_forward')
            else:
                b = botao('Enviar proposta', enviar, icone_nome='send')
                b.bind_enabled_from(d, 'aceite')
        with ui.row().classes('w-full items-center gap-3 q-mt-md'):
            ui.html(f'{icone("cloud_done")} ').classes('text-grey-7')
            ui.label('Rascunho salvo neste navegador a cada mudança. Os anexos só ficam enquanto a página estiver '
                     'aberta.').classes('text-caption text-grey-7 col')  # fmt: skip
            ui.button('Recomeçar', on_click=recomecar).props('flat dense no-caps color=grey-8')
            if com_teste:
                ui.button('Preencher com dados de teste', icon='science', on_click=preencher_teste).props(
                    'flat dense no-caps color=secondary'
                )

    def opcoes(chave: str, valores: dict[str, tuple[str, str]], ao_mudar=None):
        with ui.element('div').classes('cc-opcoes w-full').props('role="radiogroup"'):
            for valor, (titulo, texto) in valores.items():
                marcada = d[chave] == valor

                def escolher(v=valor):
                    d[chave] = v
                    salvar_rascunho()
                    if ao_mudar:
                        ao_mudar()
                    tela.refresh()

                cartao = ui.element('div').classes('cc-opcao' + (' marcada' if marcada else ''))
                cartao.props(f'role="radio" aria-checked="{"true" if marcada else "false"}" tabindex="0"')
                cartao.on('click', escolher).on('keydown.enter', escolher).on('keydown.space', escolher)
                with cartao:
                    ui.html(icone('radio_button_checked' if marcada else 'radio_button_unchecked'))
                    ui.html(f'<div><strong>{escape(titulo)}</strong><span>{escape(texto)}</span></div>')

    def etapa_quem():
        with bloco('Quem está preenchendo'):
            opcoes('quem', {'eu': ('Eu mesmo', 'A proposta é minha ou da minha empresa.'),
                            'corretor': ('Sou corretor', 'Preencho por quem quer entrar; ele é quem assina.')})  # fmt: skip
            if d['quem'] == 'corretor':
                with ui.element('div').classes('grid grid-cols-1 sm:grid-cols-2 gap-4 w-full'):
                    auto(ui.input('Seu nome').props('outlined'), 'corretor_nome')
                    auto(ui.input('Seu e-mail').props('outlined type=email'), 'corretor_email')
        with bloco('Candidato', subtitulo='Quem está pedindo para entrar no Clube.'):
            opcoes('tipo', {'pf': ('Pessoa física', 'Nome e CPF'), 'pj': ('Empresa', 'Razão social e CNPJ')})
            pj = d['tipo'] == 'pj'
            with ui.element('div').classes('grid grid-cols-1 sm:grid-cols-2 gap-4 w-full'):
                auto(ui.input('Razão social da empresa' if pj else 'Nome completo').props('outlined'), 'nome')
                auto(ui.input('CNPJ da empresa' if pj else 'CPF').props('outlined inputmode=numeric'), 'documento')
            auto(ui.select({k: v for k, v in ATUACOES.items()}, label='Atuação no mercado de café (pode mais de uma)',
                           multiple=True).props('outlined use-chips').classes('w-full'), 'atuacoes')  # fmt: skip
            ui.label('De fora do Brasil? O CPF ou CNPJ brasileiro continua obrigatório: a Receita Federal emite os '
                     'dois para estrangeiros.').classes('text-caption text-grey-7')  # fmt: skip

    def etapa_contato():
        pj = d['tipo'] == 'pj'
        brasil = (d['pais'] or 'Brasil') == 'Brasil'
        contato = bloco('Contato', subtitulo='É para este e-mail que vai o pedido de assinatura da proposta.')
        with contato, ui.element('div').classes('grid grid-cols-1 sm:grid-cols-2 gap-4 w-full'):
            auto(ui.input('E-mail da empresa' if pj else 'E-mail').props('outlined type=email'), 'email')
            auto(ui.input('Telefone com DDD' if brasil else 'Telefone com código do país').props(
                    'outlined inputmode=tel'), 'telefone')  # fmt: skip
        with bloco('Onde fica'), ui.element('div').classes('grid grid-cols-1 sm:grid-cols-3 gap-4 w-full'):
            pais = auto(ui.select(PAISES, label='País', with_input=True, new_value_mode='add-unique').props(
                'outlined'), 'pais')  # fmt: skip
            pais.on_value_change(lambda _: tela.refresh())
            auto(ui.input('Município').props('outlined'), 'cidade')
            if brasil:
                auto(ui.select(UFS, label='UF').props('outlined'), 'uf')

    def etapa_assinam():
        with bloco('Pessoas que assinam pela empresa', subtitulo='Cada uma com o próprio nome e CPF, conforme o '
                   'contrato social ou a procuração. Todas assinam a proposta e, depois, cada contrato da empresa.'):  # fmt: skip
            for i, r in enumerate(d['representantes']):
                with (
                    ui.element('div')
                    .classes('cc-pilha apertada w-full q-pa-md rounded-borders')
                    .style('border:1px solid var(--linha)')
                ):
                    with ui.row().classes('w-full items-center justify-between'):
                        ui.label(f'Pessoa {i + 1}').classes('text-weight-bold')
                        if len(d['representantes']) > 1:
                            ui.button('Remover', icon='close', on_click=lambda i=i: (
                                d['representantes'].pop(i), salvar_rascunho(), tela.refresh())).props(
                                'flat dense no-caps color=negative')  # fmt: skip
                    with ui.element('div').classes('grid grid-cols-1 sm:grid-cols-2 gap-4 w-full'):
                        auto(ui.input('Nome completo').props('outlined'), 'nome', r)
                        auto(ui.input('CPF').props('outlined inputmode=numeric'), 'cpf', r)
                        auto(ui.input('E-mail').props('outlined type=email'), 'email', r)
                        auto(ui.input('Função', placeholder='Sócio, diretor...').props('outlined'), 'funcao', r)
            ui.button('Mais alguém assina pela empresa', icon='person_add', on_click=lambda: (
                d['representantes'].append(_pessoa()), salvar_rascunho(), tela.refresh())).props(
                'flat no-caps color=primary')  # fmt: skip

    def _upload(rotulo: str, ao_receber, multiplo: bool = False):
        async def receber(e: events.UploadEventArguments):
            ao_receber(Arquivo(e.file.name, e.file.content_type, await e.file.read()))

        ui.upload(
            label=rotulo, auto_upload=True, multiple=multiplo, max_file_size=DEZ_MB, on_upload=receber,
            on_rejected=lambda: ui.notify('Arquivo acima de 10 MB.', type='warning'),
        ).props(f'accept={ACEITOS} flat bordered color=grey-2 text-color=primary').classes('w-full')  # fmt: skip

    def etapa_proponentes():
        ui.label('Duas pessoas que conhecem você e o seu trabalho: membros do Clube ou nomes reconhecidos no mercado '
                 'de café. Cada uma recebe a proposta por e-mail e assina a recomendação.').classes(
            'text-body1 text-grey-8')  # fmt: skip
        for i, p in enumerate(d['proponentes']):
            with bloco(f'Proponente {i + 1}'):
                with ui.element('div').classes('grid grid-cols-1 sm:grid-cols-3 gap-4 w-full'):
                    auto(ui.input('Nome completo').props('outlined'), 'nome', p)
                    auto(ui.input('E-mail').props('outlined type=email'), 'email', p)
                    auto(ui.input('Telefone com DDD').props('outlined inputmode=tel'), 'telefone', p)
                carta = arquivos['cartas'][i]
                if carta:
                    with ui.row().classes('items-center gap-2'):
                        ui.icon('attach_file', color='primary')
                        ui.label(f'Carta anexada: {carta.nome}').classes('text-body2')
                        ui.button('Trocar', on_click=lambda i=i: (arquivos['cartas'].__setitem__(i, None),
                                                                  tela.refresh())).props('flat dense no-caps')  # fmt: skip
                else:

                    def guardar(arquivo: Arquivo, i=i):
                        arquivos['cartas'][i] = arquivo
                        tela.refresh()

                    _upload('Carta de recomendação (PDF ou imagem, até 10 MB)', guardar)

    def etapa_documentos():
        with bloco('Outros documentos (opcional)', subtitulo='Referências, contrato social, declaração de '
                   'propriedade. Ajudam o comitê, mas nenhum é obrigatório.'):  # fmt: skip
            for j, a in enumerate(arquivos['documentos']):
                with ui.row().classes('items-center gap-2'):
                    ui.icon('description', color='primary')
                    ui.label(a.nome).classes('text-body2')
                    ui.button(icon='close', on_click=lambda j=j: (arquivos['documentos'].pop(j), tela.refresh())).props(
                        'flat round dense color=grey-7'
                    )

            def guardar(arquivo: Arquivo):
                arquivos['documentos'].append(arquivo)
                tela.refresh()

            _upload('Documentos (pode mais de um)', guardar, multiplo=True)

    def etapa_revisao():
        pj = d['tipo'] == 'pj'

        def corrigir(etapa):
            return lambda: ir(etapa)

        with bloco('Candidato', corrigir('quem')), grade():
            campo('Tipo', 'Empresa' if pj else 'Pessoa física')
            campo('Razão social' if pj else 'Nome', d['nome'])
            campo('CNPJ' if pj else 'CPF', d['documento'])
            campo('Atuação', ', '.join(ATUACOES.get(a, a) for a in d['atuacoes'] or []))
            if d['quem'] == 'corretor':
                campo('Preenchido por', f'{d["corretor_nome"]} (corretor)')
        with bloco('Contato e local', corrigir('contato')), grade():
            campo('E-mail', d['email'])
            campo('Telefone', d['telefone'])
            campo('Local', f'{d["cidade"]}/{d["uf"]}' if (d['pais'] or 'Brasil') == 'Brasil'
                  else f'{d["cidade"]}, {d["pais"]}')  # fmt: skip
        if pj:
            with bloco('Quem assina pela empresa', corrigir('assinam')), grade():
                for r in d['representantes']:
                    campo(r['funcao'] or 'Assina', f'{r["nome"]} · {r["cpf"]}')
        with bloco('Proponentes', corrigir('proponentes')), grade():
            for i, p in enumerate(d['proponentes']):
                carta = arquivos['cartas'][i]
                campo(f'Proponente {i + 1}', f'{p["nome"]} · {p["email"]}' + ('' if carta else ' · sem carta'))
        with bloco('Documentos', corrigir('documentos')):
            ui.label(', '.join(a.nome for a in arquivos['documentos']) or 'Nenhum documento extra.').classes(
                'text-body2'
            )
        with bloco('Termos do Clube', subtitulo='Quem assina pelo candidato confirma o aceite no próprio link.'):
            aviso_simulado('Textos simulados. As versões definitivas vêm do escritório jurídico.')
            from app.ui.publico.adesao import _textos_dos_termos

            with (
                ui.scroll_area()
                .classes('w-full h-64 rounded-borders')
                .style('border:1px solid var(--linha); background: var(--superficie-2)')
            ):
                _textos_dos_termos()
            d.setdefault('aceite', False)
            ui.checkbox(
                f'Li e aceito os {len(DOCUMENTOS_ACEITE)} documentos acima: {"; ".join(DOCUMENTOS_ACEITE)}.'
            ).bind_value(d, 'aceite')
            ui.link('Abrir os termos numa página separada', '/termos-do-clube', new_tab=True).classes('text-caption')

    with conteudo:
        titulo_pagina('Propor adesão ao Clube', 'Leva uns 5 minutos. Depois que você (ou quem assina pela empresa) e '
                      'os 2 proponentes assinarem, a proposta vai ao comitê de admissão.')  # fmt: skip
        with ui.element('div').classes('cc-pilha w-full'):
            tela()


def _resumo_enviada(proposta) -> dict:
    from app.ui.publico.adesao import _resumo

    return _resumo(proposta)
