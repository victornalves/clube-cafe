"""Minha conta (G): a pessoa, o e-CPF, o celular, por quem opera e, para quem administra, as pessoas da empresa."""

from datetime import date, timedelta

from nicegui import ui

from app.db import sessao
from app.domain.catalogos import ATUACOES
from app.domain.formatos import formatar_documento, formatar_telefone
from app.domain.models import Papel, PerfilVinculo, TipoPessoa, Usuario
from app.services import acessos, assinatura, membros
from app.services.acessos import PERFIS, DadosInclusao
from app.ui.componentes import aviso, bloco, botao, cabecalho, campo, chip, grade, notificar_erros, vazio
from app.ui.tema import operar_por, pagina

SITUACAO = {'aguardando': ('Aguardando o backoffice', 'caramelo'), 'aprovado': ('Aprovado', 'verde'),
            'recusado': ('Recusado', 'erro')}  # fmt: skip
EMISSORES = ['AC Certisign RFB G5', 'AC Serasa RFB v5', 'AC Valid RFB v5', 'AC Soluti Múltipla v5', 'AC Safeweb RFB v5']


@pagina('/conta', Papel.MEMBRO, 'Minha conta')
def minha_conta(usuario: Usuario):
    @ui.refreshable
    def tela():
        with sessao() as s:
            u = s.get(Usuario, usuario.id)
            vinculo = membros.vinculo_ativo(s, usuario)
            eu = vinculo.membro
            vinculos = membros.vinculos_do_usuario(s, usuario)
            admin = vinculo.perfil == PerfilVinculo.ADMINISTRADOR
            pessoas = [(v.id, v.usuario.nome, v.usuario.email, v.funcao, v.assina, v.perfil, v.termos_aceitos_em,
                        v.usuario.senha_hash is not None, v.usuario_id == usuario.id) for v in eu.vinculos]  # fmt: skip
            admins = [v.usuario.nome for v in eu.vinculos if v.perfil == PerfilVinculo.ADMINISTRADOR]
            pedidos = acessos.do_membro(s, usuario) if admin else []
            cert = assinatura.certificado(u)
            celular, ultimo = u.celular, u.acesso_anterior_em

        with ui.element('div').classes('cc-pilha larga'):
            with bloco('Você'), grade():
                campo('Nome', usuario.nome)
                campo('CPF', formatar_documento(usuario.cpf or ''))
                campo('E-mail de acesso', usuario.email)
                campo('Acesso anterior', ultimo.astimezone().strftime('%d/%m/%Y às %H:%M') if ultimo else '—')

            _certificado(usuario, cert, tela.refresh)
            _celular(usuario, celular, tela.refresh)

            quem = bloco('Por quem você opera', subtitulo='Escolha a empresa (ou você mesmo) em nome de quem quer '
                         'registrar e assinar agora.')  # fmt: skip
            with quem, ui.element('div').classes('cc-lista w-full'):
                for v in vinculos:
                    with ui.element('div').classes('cc-lista-item'):
                        with ui.element('div').style('min-width:0; flex:1'):
                            ui.label(v.membro.nome).classes('titulo')
                            ui.label(f'{v.funcao} · {PERFIS[v.perfil]}'
                                         f'{" · assina os contratos" if v.assina else " · não assina"}').classes('sub')  # fmt: skip
                        with ui.element('div').classes('fim'):
                            if v.id == vinculo.id:
                                chip('Agora', 'verde')
                            else:
                                botao('Operar por', lambda m=v.membro_id: operar_por(m), tipo='texto', compacto=True)

            with bloco(f'Membro: {eu.nome}'):
                with grade():
                    campo('CPF ou CNPJ', formatar_documento(eu.documento))
                    campo('Local', f'{eu.cidade}/{eu.uf}' if eu.uf else f'{eu.cidade}, {eu.pais}')
                    campo('Membro desde', eu.membro_desde.strftime('%d/%m/%Y'))
                    campo('Atuação', ', '.join(ATUACOES.get(a, a) for a in eu.atuacoes or []))
                with ui.row().classes('gap-2'):
                    chip('Pode vender' if eu.pode_vender else 'Não vende', 'verde' if eu.pode_vender else '')
                    chip('Emite CPR' if eu.emite_cpr else 'Sem CPR: registra no Clube', 'verde' if eu.emite_cpr else '')
                ui.label('Para mudar dados do membro ou as habilitações, fale com o backoffice.').classes(
                    'text-body2 text-grey-7'
                )

            if eu.tipo_pessoa == TipoPessoa.PJ or admin:
                _pessoas(usuario, pessoas, admin, admins, tela.refresh)
            if admin:
                _pedidos(pedidos)

    cabecalho('Minha conta', 'Seus dados, seu certificado e as pessoas que agem pela empresa.')
    tela()


def _certificado(usuario: Usuario, cert, recarregar):
    with bloco('Certificado digital (e-CPF)', subtitulo='Toda assinatura no Clube usa o seu e-CPF, além do código '
               'por e-mail ou WhatsApp.').props('id=certificado'):  # fmt: skip
        if cert:
            with grade():
                campo('Titular', f'{cert.titular} · CPF {formatar_documento(cert.cpf)}')
                campo('Autoridade certificadora', cert.emissor)
                campo('Tipo', assinatura.TIPOS_CERTIFICADO.get(cert.tipo, cert.tipo))
                campo('Válido até', cert.validade.strftime('%d/%m/%Y'))
            if not cert.valido:
                aviso('Certificado vencido', 'Renove e cadastre o novo para continuar assinando.', 'erro')
            elif cert.validade - date.today() < timedelta(days=45):
                aviso('Vence em breve', 'Renove antes do vencimento para não travar uma assinatura.', 'atencao')
        else:
            aviso('Nenhum e-CPF cadastrado', 'Sem ele você não assina contratos.', 'atencao')
        with ui.expansion('Cadastrar outro certificado' if cert else 'Cadastrar meu e-CPF', icon='badge').classes(
            'w-full'
        ):
            with ui.element('div').classes('grid grid-cols-1 sm:grid-cols-3 gap-4 w-full q-pt-sm'):
                emissor = ui.select(EMISSORES, label='Autoridade certificadora', value=EMISSORES[0], with_input=True,
                                    new_value_mode='add-unique').props('outlined')  # fmt: skip
                tipo = ui.select(assinatura.TIPOS_CERTIFICADO, label='Tipo', value='nuvem').props('outlined')
                validade = ui.input('Válido até', value=(date.today() + timedelta(days=365)).isoformat()).props(
                    'outlined type=date'
                )
            ui.label('Simulado: na versão final, você conecta o certificado e o sistema lê o titular, o CPF e a '
                     'validade dele. Só vale certificado com o seu CPF.').classes('text-caption text-grey-7')  # fmt: skip

            def salvar():
                def gravar():
                    with sessao() as s:
                        assinatura.cadastrar_certificado(s, usuario, emissor.value, tipo.value,
                                                         date.fromisoformat(validade.value))  # fmt: skip

                if notificar_erros(gravar):
                    ui.notify('Certificado cadastrado.', type='positive')
                    recarregar()

            botao('Cadastrar certificado', salvar, icone_nome='badge', tipo='secundario')


def _celular(usuario: Usuario, celular: str | None, recarregar):
    caixa = bloco('Celular', subtitulo='Para receber o código de assinatura por WhatsApp (simulado: nada é enviado).')
    with caixa, ui.row().classes('items-center gap-3 w-full'):
        campo_cel = ui.input('Celular com DDD', value=formatar_telefone(celular) if celular else '').props(
            'outlined inputmode=tel'
        )

        def salvar():
            def gravar():
                with sessao() as s:
                    assinatura.cadastrar_celular(s, usuario, campo_cel.value)

            if notificar_erros(gravar):
                ui.notify('Celular salvo.', type='positive')
                recarregar()

        botao('Salvar', salvar, tipo='secundario', compacto=True)


def _pessoas(usuario: Usuario, pessoas, admin: bool, admins: list[str], recarregar):
    sub = ('Como administrador, você pede ao backoffice a inclusão ou a saída de pessoas. Quem entra aceita os termos '
           'do Clube no primeiro acesso.') if admin else (
           f'Para incluir ou tirar alguém, fale com um administrador: {", ".join(admins)}.')  # fmt: skip
    with bloco('Pessoas da empresa', subtitulo=sub):
        with ui.element('div').classes('cc-lista w-full'):
            for vid, nome, email, funcao, assina, perfil, termos, tem_senha, sou_eu in pessoas:
                with ui.element('div').classes('cc-lista-item'):
                    ui.icon('draw' if assina else 'visibility', color='primary' if assina else 'grey-6')
                    with ui.element('div').style('min-width:0; flex:1'):
                        ui.label(f'{nome}{" (você)" if sou_eu else ""}').classes('titulo')
                        situacao = 'aguardando o primeiro acesso' if not tem_senha else (
                            'termos aceitos' if termos else 'termos pendentes')  # fmt: skip
                        ui.label(f'{funcao} · {PERFIS[perfil]} · {"assina" if assina else "não assina"} · '
                                 f'{situacao}').classes('sub')  # fmt: skip
                    if admin and not sou_eu:
                        with ui.element('div').classes('fim'):
                            botao('Pedir saída', lambda v=vid, n=nome: _dialogo_saida(usuario, v, n, recarregar),
                                  tipo='perigo-texto', compacto=True)  # fmt: skip
        if admin:
            botao('Pedir a inclusão de uma pessoa', lambda: _dialogo_inclusao(usuario, recarregar),
                  icone_nome='person_add', tipo='secundario')  # fmt: skip


def _dialogo_inclusao(usuario: Usuario, recarregar):
    with ui.dialog() as dialogo, ui.card().classes('w-full gap-3'):
        ui.label('Pedir a inclusão de uma pessoa').classes('text-h6')
        ui.label('O backoffice confere e aprova. A pessoa recebe um e-mail para criar a senha.').classes(
            'text-body2 text-grey-8'
        )
        nome = ui.input('Nome completo').props('outlined').classes('w-full')
        with ui.row().classes('w-full no-wrap gap-3'):
            cpf = ui.input('CPF').props('outlined inputmode=numeric').classes('col')
            funcao = ui.input('Função', placeholder='Analista, procurador...').props('outlined').classes('col')
        email = ui.input('E-mail').props('outlined type=email').classes('w-full')
        perfil = ui.radio({PerfilVinculo.USUARIO: 'Usuário: registra e acompanha',
                           PerfilVinculo.ADMINISTRADOR: 'Administrador: também pede inclusão e saída de pessoas'},
                          value=PerfilVinculo.USUARIO)  # fmt: skip
        assina = ui.checkbox('Assina os contratos pela empresa (com o próprio e-CPF)')
        observacao = ui.textarea('Observação para o backoffice (opcional)').props('outlined autogrow').classes('w-full')

        def enviar():
            def gravar():
                with sessao() as s:
                    acessos.pedir_inclusao(s, usuario, DadosInclusao(nome.value, cpf.value, email.value, funcao.value,
                                                                     assina.value, perfil.value, observacao.value))  # fmt: skip

            if notificar_erros(gravar):
                dialogo.close()
                ui.notify('Pedido enviado ao backoffice.', type='positive')
                recarregar()

        with ui.row().classes('w-full justify-end gap-2'):
            ui.button('Cancelar', on_click=dialogo.close).props('flat no-caps')
            botao('Enviar pedido', enviar, icone_nome='send')
    dialogo.open()


def _dialogo_saida(usuario: Usuario, vinculo_id: int, nome: str, recarregar):
    with ui.dialog() as dialogo, ui.card().classes('w-full gap-3'):
        ui.label(f'Pedir a saída de {nome}').classes('text-h6')
        ui.label(
            'Aprovada pelo backoffice, a pessoa deixa de agir pela empresa. Registros já assinados não mudam.'
        ).classes('text-body2 text-grey-8')
        observacao = ui.textarea('Motivo (opcional)').props('outlined autogrow').classes('w-full')

        def enviar():
            def gravar():
                with sessao() as s:
                    acessos.pedir_saida(s, usuario, vinculo_id, observacao.value)

            if notificar_erros(gravar):
                dialogo.close()
                ui.notify('Pedido enviado ao backoffice.', type='positive')
                recarregar()

        with ui.row().classes('w-full justify-end gap-2'):
            ui.button('Cancelar', on_click=dialogo.close).props('flat no-caps')
            botao('Pedir saída', enviar, tipo='perigo')
    dialogo.open()


def _pedidos(pedidos):
    with bloco('Pedidos ao backoffice'):
        if not pedidos:
            vazio('Nenhum pedido feito.')
        with ui.element('div').classes('cc-lista w-full'):
            for p in pedidos:
                rotulo, tom = SITUACAO[p.situacao]
                with ui.element('div').classes('cc-lista-item'):
                    ui.icon('person_add' if p.tipo == 'inclusao' else 'person_remove', color='grey-7')
                    with ui.element('div').style('min-width:0; flex:1'):
                        ui.label(f'{"Inclusão" if p.tipo == "inclusao" else "Saída"} de {p.nome}').classes('titulo')
                        detalhe = f'Pedido em {p.criado_em.astimezone():%d/%m/%Y} por {p.pedido_por.nome}'
                        if p.motivo_recusa:
                            detalhe += f' · motivo: {p.motivo_recusa}'
                        ui.label(detalhe).classes('sub')
                    with ui.element('div').classes('fim'):
                        chip(rotulo, tom)
