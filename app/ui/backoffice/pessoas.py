"""Pessoas: quem tem acesso ao Clube e por quais membros opera."""

from app.domain.models import Papel, Usuario
from app.ui.componentes import bloco, cabecalho, vazio
from app.ui.tema import pagina


@pagina('/backoffice/pessoas', Papel.OPERADOR, 'Pessoas')
def tela_pessoas(operador: Usuario):
    cabecalho('Pessoas', 'Quem tem acesso ao Clube e por quais membros opera.')
    with bloco():
        vazio('Em construção.')
