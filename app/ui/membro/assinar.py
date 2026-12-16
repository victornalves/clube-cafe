"""Assinar o contrato (F): revisar, confirmar o código, assinar com o e-CPF e ver o comprovante."""

import asyncio
from datetime import UTC, datetime
from html import escape

from nicegui import ui

from app.db import sessao
from app.domain.catalogos import MODALIDADES
from app.domain.estados import Estado
from app.domain.formatos import formatar_documento, formatar_inteiro, formatar_reais
from app.domain.models import Papel, PapelNoRegistro, TipoDocumento, TipoPessoa, Usuario
from app.services import assinatura, auth, envelopes, membros, registros
from app.services.erros import NaoEncontrado
from app.ui.componentes import (
    aviso,
    bloco,
    botao,
    cabecalho,
    campo,
    chip,
    entrega_por_extenso,
    etapas,
    grade,
    icone,
    notificar_erros,
)
from app.ui.membro.detalhe import ver_documento
from app.ui.tema import aviso_simulado, pagina

PASSOS = ['Revisar', 'Confirmar identidade', 'Assinar com e-CPF', 'Pronto']
PAPEL = {PapelNoRegistro.VENDEDOR: 'vendedor', PapelNoRegistro.COMPRADOR: 'comprador',
         PapelNoRegistro.CORRETOR: 'corretor'}  # fmt: skip
NOME_DOC = {TipoDocumento.CONTRATO: 'Contrato de compra e venda', TipoDocumento.CPR: 'Cédula de Produto Rural (CPR)'}


def _hora(momento: datetime) -> str:
    return momento.astimezone().strftime('%d/%m/%Y, às %H:%M:%S')


def _carregar(usuario: Usuario, registro_id: int) -> dict:
    """Uma foto do envelope, sem objetos ligados à sessão."""
    with sessao() as s:
        registro = registros.obter(s, usuario, registro_id)
        envelope = envelopes.atual(registro)
        eu = membros.do_usuario(s, usuario)
        minha = envelopes.minha_pendente(envelope, eu.id, usuario.id) if envelope else None
        assinada = next((a for a in (envelope.assinaturas if envelope else [])
                         if a.membro_id == eu.id and a.usuario_id == usuario.id and a.assinado_em), None)  # fmt: skip
        codigo = assinatura.codigo_atual(s, usuario, envelope.id) if envelope else None
        u = s.get(Usuario, usuario.id)
        return {
            'id': registro.id, 'numero': registro.numero, 'estado': registro.estado, 'com_cpr': registro.com_cpr,
            'vendedor': registro.vendedor.nome, 'comprador': registro.comprador.nome,
            'corretores': [f'{m.nome} ({lado})' for m, lado in registro.corretores],
            'sacas': registro.sacas, 'preco': registro.preco_saca, 'valor': registro.valor_total,
            'entrega': entrega_por_extenso(registro), 'armazem': registro.armazem, 'regiao': registro.regiao,
            'modalidade': MODALIDADES[registro.modalidade.value][0],
            'envelope': None if envelope is None else {
                'versao': envelope.versao, 'expira_em': envelope.expira_em,
                'documentos': [(d.id, d.tipo, d.sha256) for d in envelope.documentos],
                'assinaturas': [
                    (a.nome_assinante + (f' pela {a.membro.nome}' if a.membro.tipo_pessoa == TipoPessoa.PJ else ''),
                     PAPEL[a.papel], a.assinado_em)
                    for a in envelope.assinaturas
                ],
            },
            'minha': None if minha is None else {
                'papel': PAPEL[minha.papel], 'documentos': list(minha.documentos), 'pela': eu.nome,
                'pj': eu.tipo_pessoa == TipoPessoa.PJ,
            },
            'assinada_em': assinada.assinado_em if assinada else None,
            'meus_documentos': list(assinada.documentos) if assinada else [],
            'codigo_confirmado': bool(codigo and codigo.confirmado_em
                                      and datetime.now(UTC) - codigo.confirmado_em < assinatura.VALIDADE_CODIGO),
            'email': u.email, 'celular': assinatura.mascarar_celular(u.celular),
            'certificado': assinatura.certificado(u),
        }  # fmt: skip


@pagina('/registros/{registro_id}/assinar', Papel.MEMBRO, 'Assinar', ativo='/registros')
def tela_assinar(usuario: Usuario, registro_id: int):
    try:
        d = _carregar(usuario, registro_id)
    except NaoEncontrado:
        cabecalho('Registro não encontrado', 'Ele não existe ou você não é parte dele.')
        return
    estado = {'passo': 1, 'canal': 'email', 'codigo_demo': None, 'li': False}
    if d['assinada_em']:
        estado['passo'] = 4
    elif d['codigo_confirmado']:
        estado['passo'] = 3

    cabecalho(f'Assinar o registro {d["numero"]}', f'{d["vendedor"]} → {d["comprador"]}',
              trilha=[('Meus registros', '/registros'), (d['numero'], f'/registros/{d["id"]}'), ('Assinar', None)])  # fmt: skip

    if not d['assinada_em'] and (d['minha'] is None or d['estado'] != Estado.AGUARDANDO_ASSINATURAS):
        motivo = ('A janela de assinatura terminou. Quem criou o registro pode reabrir.'
                  if d['estado'] == Estado.JANELA_EXPIRADA else 'Não há assinatura sua pendente neste registro.')  # fmt: skip
        aviso('Nada para assinar agora', motivo, 'atencao')
        botao('Ver o registro', lambda: ui.navigate.to(f'/registros/{d["id"]}'), tipo='secundario')
        return

    @ui.refreshable
    def corpo():
        passo = estado['passo']
        etapas(PASSOS, passo)
        if passo < 4:
            with ui.row().classes('items-center gap-2'):
                ui.icon('timer', color='accent')
                relogio = ui.label().classes('cc-cronometro text-body1')

                def tique():
                    resta = int((d['envelope']['expira_em'] - datetime.now(UTC)).total_seconds())
                    if resta <= 0:
                        relogio.text = 'A janela de assinatura terminou.'
                        relogio.classes(add='acabando')
                        return
                    relogio.text = f'{resta // 60:02d}:{resta % 60:02d} para a janela fechar'
                    if resta < 180:
                        relogio.classes(add='acabando')

                tique()
                ui.timer(1, tique)
        {1: passo_revisar, 2: passo_codigo, 3: passo_certificado, 4: passo_pronto}[passo]()

    def ir(passo: int):
        estado['passo'] = passo
        corpo.refresh()
        ui.run_javascript('window.scrollTo(0, 0)')

    def documentos(lista):
        with ui.element('div').classes('cc-lista w-full'):
            for doc_id, tipo, sha in lista:
                with ui.element('div').classes('cc-lista-item'):
                    ui.icon('picture_as_pdf', color='secondary', size='28px')
                    with ui.element('div').style('min-width:0; flex:1'):
                        ui.label(NOME_DOC[tipo]).classes('titulo')
                        ui.label(f'SHA-256 {sha[:16]}…').classes('sub cc-num')
                    botao('Ver', lambda i=doc_id, t=tipo: ver_documento(usuario, i, NOME_DOC[t]),
                          tipo='texto', icone_nome='visibility', compacto=True)  # fmt: skip

    def passo_revisar():
        minha = d['minha']
        docs = ' e a '.join('Contrato' if t == TipoDocumento.CONTRATO else 'CPR' for t in minha['documentos'])
        pela = f', pela {minha["pela"]}' if minha['pj'] else ''
        aviso(f'Você assina o {docs} como {minha["papel"]}{pela}',
              'Confira o resumo. Os documentos completos estão a um clique, se quiser ler antes.', 'info', 'draw')  # fmt: skip
        with bloco('O que foi combinado'), grade():
            campo('Vendedor', d['vendedor'])
            campo('Comprador', d['comprador'])
            if d['corretores']:
                campo('Corretor', ', '.join(d['corretores']))
            campo('Quantidade', f'{formatar_inteiro(d["sacas"])} sacas de 60 kg de café')
            campo('Preço por saca', f'R$ {formatar_reais(d["preco"])}', True)
            campo('Valor total', f'R$ {formatar_reais(d["valor"])}', True)
            campo('Entrega', d['entrega'])
            campo('Liquidação', d['modalidade'])
            if d['armazem']:
                campo('Armazém', f'{d["armazem"]} · {d["regiao"]}')
            campo('Registro', 'Na B3, com CPR' if d['com_cpr'] else 'No Clube, sem CPR')
        with bloco('Documentos do envelope', subtitulo='O hash identifica a versão exata que você assina.'):
            documentos(d['envelope']['documentos'])
        with bloco('Quem assina'):
            _assinantes(d['envelope']['assinaturas'])
        li = ui.checkbox('Li o resumo, conferi os dados e concordo com os termos dos documentos acima.').bind_value(
            estado, 'li'
        )
        with ui.row().classes('w-full justify-between items-center'):
            ui.button('Agora não', on_click=lambda: ui.navigate.to(f'/registros/{d["id"]}')).props(
                'flat no-caps color=grey-8'
            )
            b = botao('Continuar', lambda: ir(2), icone_nome='arrow_forward')
            b.bind_enabled_from(li, 'value')

    def passo_codigo():
        with bloco('Confirme que é você', subtitulo='Enviamos um código de 6 dígitos. Escolha onde quer receber.'):
            with ui.element('div').classes('cc-opcoes w-full'):
                opcoes = {
                    'email': ('E-mail', assinatura.mascarar_email(d['email']), True),
                    'whatsapp': ('WhatsApp', d['celular'] or 'Cadastre um celular em Minha conta', bool(d['celular'])),
                }
                for canal, (titulo, texto, ativo) in opcoes.items():
                    marcada = estado['canal'] == canal
                    cartao = ui.element('div').classes('cc-opcao' + (' marcada' if marcada else ''))
                    cartao.props(f'role="radio" aria-checked="{str(marcada).lower()}" tabindex="0"')
                    if not ativo:
                        cartao.style('opacity:.55; cursor:not-allowed')
                    else:
                        cartao.on('click', lambda c=canal: (estado.update(canal=c), corpo.refresh()))
                    with cartao:
                        ui.html(icone('mail' if canal == 'email' else 'chat'))
                        ui.html(f'<div><strong>{titulo}</strong><span>{escape(texto)}</span></div>')

            def enviar():
                resultado = {}

                def gravar():
                    with sessao() as s:
                        resultado['codigo'] = assinatura.pedir_codigo(s, usuario, d['id'], estado['canal'])

                if notificar_erros(gravar):
                    estado['codigo_demo'] = resultado['codigo']
                    ui.notify('Código enviado.', type='positive')
                    corpo.refresh()

            botao('Enviar código' if not estado['codigo_demo'] else 'Enviar outro código', enviar,
                  tipo='primario' if not estado['codigo_demo'] else 'texto', icone_nome='send')  # fmt: skip
            if estado['codigo_demo']:
                if estado['canal'] == 'whatsapp':
                    aviso_simulado('WhatsApp simulado: nada foi enviado. A mensagem ficou em Notificações.')
                if auth.login_demo_ligado():
                    aviso_simulado(f'Demonstração: o código é {estado["codigo_demo"]} (também em Notificações).')
                codigo = (
                    ui.input('Código de 6 dígitos')
                    .props('outlined inputmode=numeric maxlength=6 autocomplete=one-time-code autofocus')
                    .classes('w-64 cc-num')
                )

                def confirmar():
                    def gravar():
                        with sessao() as s:
                            assinatura.confirmar_codigo(s, usuario, d['id'], codigo.value or '')

                    if notificar_erros(gravar):
                        ir(3)

                codigo.on('keydown.enter', confirmar)
                botao('Confirmar código', confirmar, icone_nome='check')
        ui.button('Voltar ao resumo', icon='arrow_back', on_click=lambda: ir(1)).props('flat no-caps')

    def passo_certificado():
        cert = d['certificado']
        with bloco('Assine com o seu e-CPF', subtitulo='A assinatura usa sempre o certificado digital da própria '
                   'pessoa, ligado ao CPF dela.'):  # fmt: skip
            if cert is None:
                aviso('Você ainda não tem um e-CPF cadastrado', 'Cadastre o seu certificado em Minha conta e volte '
                      'para assinar. A janela continua correndo.', 'erro')  # fmt: skip
                botao('Ir para Minha conta', lambda: ui.navigate.to('/conta#certificado'), tipo='secundario')
                return
            with ui.element('div').classes('cc-opcao marcada').style('max-width:520px'):
                ui.html(icone('badge'))
                ui.html(
                    f'<div><strong>{escape(cert.titular)}</strong>'
                    f'<span>CPF {formatar_documento(cert.cpf)} · e-CPF {escape(cert.tipo)}</span>'
                    f'<span>{escape(cert.emissor)} · válido até {cert.validade:%d/%m/%Y}</span></div>'
                )
            if not cert.valido:
                aviso('Certificado vencido', 'Renove o e-CPF e cadastre o novo em Minha conta.', 'erro')
                return
            aviso_simulado('Assinatura simulada. Na versão final, este passo abre o aplicativo do seu certificado '
                           '(token, nuvem ou arquivo A1) para você digitar o PIN.')  # fmt: skip

            async def assinar():
                await asyncio.sleep(1.2)  # o tempo de "falar com o certificado", para a demonstração parecer real

                def gravar():
                    with sessao() as s:
                        assinatura.assinar(s, usuario, d['id'])

                if notificar_erros(gravar):
                    d.update(_carregar(usuario, d['id']))
                    ir(4)

            botao('Assinar com e-CPF', assinar, icone_nome='draw')

    def passo_pronto():
        @ui.refreshable
        def situacao():
            atual = _carregar(usuario, d['id'])
            faltam = [a for a in atual['envelope']['assinaturas'] if not a[2]]
            if faltam:
                aviso('Sua assinatura está feita', (f'Faltam {len(faltam)} assinaturas. ' if len(faltam) > 1
                      else 'Falta 1 assinatura. ') +
                      'Avisamos você por e-mail quando todas estiverem prontas.', 'sucesso')  # fmt: skip
            elif atual['com_cpr']:
                aviso('Todas as partes assinaram', 'O registro da CPR na B3 está em processamento.', 'sucesso')
            else:
                aviso('Contrato registrado no Clube', 'Todas as partes assinaram. O contrato já vale.', 'sucesso')
            with bloco('Assinaturas'):
                _assinantes(atual['envelope']['assinaturas'])

        situacao()
        ui.timer(5, situacao.refresh)
        with bloco('Comprovante da sua assinatura'), grade():
            campo('Assinado em', _hora(d['assinada_em']) if d['assinada_em'] else '—')
            campo('Registro', f'{d["numero"]} · envelope {d["envelope"]["versao"]}')
            if d['certificado']:
                campo('Certificado', f'e-CPF {d["certificado"].tipo} · {d["certificado"].emissor}')
            for _, tipo, sha in d['envelope']['documentos']:
                if tipo in d['meus_documentos'] or not d['meus_documentos']:
                    campo(f'SHA-256 do {"contrato" if tipo == TipoDocumento.CONTRATO else "CPR"}', sha, True)
        with ui.row().classes('gap-2'):
            botao('Ver o registro', lambda: ui.navigate.to(f'/registros/{d["id"]}'))
            botao('Voltar ao início', lambda: ui.navigate.to('/'), tipo='secundario')

    with ui.element('div').classes('cc-pilha w-full').style('max-width: 880px'):
        corpo()


def _assinantes(lista):
    with ui.element('div').classes('cc-lista w-full'):
        for nome, papel, quando in lista:
            with ui.element('div').classes('cc-lista-item'):
                ui.icon('check_circle' if quando else 'radio_button_unchecked',
                        color='primary' if quando else 'grey-6')  # fmt: skip
                with ui.element('div').style('min-width:0; flex:1'):
                    ui.label(nome).classes('titulo')
                    ui.label(papel.capitalize()).classes('sub')
                with ui.element('div').classes('fim'):
                    if quando:
                        chip(f'Assinou {quando.astimezone():%d/%m %H:%M}', 'verde')
                    else:
                        chip('Pendente', 'caramelo')
