"""Pedidos de acesso: o administrador de um membro pede a inclusão ou a saída de uma pessoa; o backoffice decide."""

from nicegui import ui

from app.domain.models import Papel, Usuario
from app.ui.componentes import bloco, cabecalho, vazio
from app.ui.tema import pagina


@pagina('/backoffice/acessos', Papel.OPERADOR, 'Pedidos de acesso')
def tela_acessos(operador: Usuario):
    cabecalho('Pedidos de acesso', 'Inclusões e saídas pedidas pelos administradores dos membros.')
    with bloco():
        vazio('Em construção.')
    ui.element('div')
