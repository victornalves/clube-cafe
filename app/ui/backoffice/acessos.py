"""Pedidos de acesso: o administrador de um membro pede a inclusão ou a saída de uma pessoa; o backoffice decide."""

from nicegui import ui

from app.db import sessao
from app.domain.formatos import formatar_documento
from app.domain.models import Papel, Usuario
from app.services import acessos
from app.services.acessos import PERFIS
from app.ui.componentes import bloco, botao, cabecalho, campo, chip, grade, notificar_erros, vazio
from app.ui.tema import pagina

SITUACAO = {
    'aguardando': ('Aguardando', 'caramelo'),
    'aprovado': ('Aprovado', 'verde'),
    'recusado': ('Recusado', 'erro'),
}


@pagina('/backoffice/acessos', Papel.OPERADOR, 'Pedidos de acesso')
def tela_acessos(operador: Usuario):
    cabecalho('Pedidos de acesso', 'Inclusões e saídas pedidas pelos administradores dos membros. Quem é incluído '
              'recebe o e-mail para entrar e aceita os termos no primeiro acesso.')  # fmt: skip

    def aprovar(pedido_id: int):
        def gravar():
            with sessao() as s:
                acessos.aprovar(s, operador, pedido_id)

        if notificar_erros(gravar):
            ui.notify('Pedido aprovado. O administrador foi avisado.', type='positive')
            lista.refresh()

    def recusar(pedido_id: int, nome: str):
        with ui.dialog() as dialogo, ui.card().classes('w-full gap-3'):
            ui.label(f'Recusar o pedido sobre {nome}').classes('text-h6')
            motivo = (
                ui.textarea('Motivo (vai para o administrador do membro)').props('outlined autogrow').classes('w-full')
            )

            def confirmar():
                def gravar():
                    with sessao() as s:
                        acessos.recusar(s, operador, pedido_id, motivo.value)

                if notificar_erros(gravar):
                    dialogo.close()
                    ui.notify('Pedido recusado.', type='positive')
                    lista.refresh()

            with ui.row().classes('w-full justify-end gap-2'):
                ui.button('Voltar', on_click=dialogo.close).props('flat no-caps')
                botao('Recusar pedido', confirmar, tipo='perigo')
        dialogo.open()

    @ui.refreshable
    def lista():
        with sessao() as s:
            pedidos = acessos.listar(s, operador)
            itens = [(p, p.membro.nome, p.membro_id, p.pedido_por.nome,
                      p.decidido_por.nome if p.decidido_por_id else None) for p in pedidos]  # fmt: skip
        abertos = [i for i in itens if i[0].situacao == 'aguardando']
        decididos = [i for i in itens if i[0].situacao != 'aguardando']
        with bloco(f'Aguardando decisão · {len(abertos)}'):
            if not abertos:
                vazio('Nenhum pedido aguardando.')
            for p, membro, membro_id, quem, _ in abertos:
                with (
                    ui.element('div')
                    .classes('cc-pilha apertada w-full q-pa-md rounded-borders')
                    .style('border:1px solid var(--linha)')
                ):
                    with ui.row().classes('w-full items-center justify-between'):
                        ui.label(f'{"Incluir" if p.tipo == "inclusao" else "Tirar"} {p.nome}').classes(
                            'text-subtitle1 text-weight-bold'
                        )
                        chip(
                            'Inclusão' if p.tipo == 'inclusao' else 'Saída',
                            'info' if p.tipo == 'inclusao' else 'marrom',
                        )
                    with grade():
                        campo('Membro', membro)
                        campo('Pedido por', f'{quem}, em {p.criado_em.astimezone():%d/%m/%Y %H:%M}')
                        campo('CPF e e-mail', f'{formatar_documento(p.cpf or "")} · {p.email}')
                        campo('Função e perfil', f'{p.funcao} · {PERFIS[p.perfil]} · '
                              f'{"assina os contratos" if p.assina else "não assina"}')  # fmt: skip
                        if p.observacao:
                            campo('Observação', p.observacao)
                    with ui.row().classes('gap-2'):
                        botao('Aprovar', lambda i=p.id: aprovar(i), icone_nome='check')
                        botao('Recusar', lambda i=p.id, n=p.nome: recusar(i, n), tipo='perigo-texto')
                        ui.link('Ver o membro', f'/backoffice/membros/{membro_id}').classes('text-primary self-center')
        with bloco('Decididos'):
            if not decididos:
                vazio('Nenhum pedido decidido ainda.')
            with ui.element('div').classes('cc-lista w-full'):
                for p, membro, _, quem, decidiu in decididos:
                    rotulo, tom = SITUACAO[p.situacao]
                    with ui.element('div').classes('cc-lista-item'):
                        with ui.element('div').style('min-width:0; flex:1'):
                            ui.label(
                                f'{"Inclusão" if p.tipo == "inclusao" else "Saída"} de {p.nome} · {membro}'
                            ).classes('titulo')
                            texto = (
                                f'Pedido por {quem} · decidido por {decidiu} em {p.decidido_em.astimezone():%d/%m/%Y}'
                            )
                            if p.motivo_recusa:
                                texto += f' · {p.motivo_recusa}'
                            ui.label(texto).classes('sub')
                        with ui.element('div').classes('fim'):
                            chip(rotulo, tom)

    with ui.element('div').classes('cc-pilha larga'):
        lista()
