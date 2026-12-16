"""Refazer a base de demonstração pela tela (16/12/2026): o mesmo que `python -m scripts.demo --apagar-tudo`.

Só existe com o login de demonstração ligado, e só para o backoffice. Apaga tudo, inclusive a auditoria: é uma
ferramenta de apresentação, não de operação.
"""

from app.domain.models import Papel, Usuario
from app.services import auth
from app.services.erros import AcessoNegado, ErroDeNegocio, exigir_papel

CONFIRMACAO = 'APAGAR'


def disponivel() -> bool:
    return auth.login_demo_ligado()


def refazer(operador: Usuario, confirmacao: str) -> tuple[int, int]:
    """Devolve quantos registros e propostas a base nova tem."""
    exigir_papel(operador, Papel.OPERADOR)
    if not disponivel():
        raise AcessoNegado('Base de demonstração indisponível neste ambiente')
    if (confirmacao or '').strip().upper() != CONFIRMACAO:
        raise ErroDeNegocio(f'Digite {CONFIRMACAO} para confirmar.')
    from scripts import demo  # o script importa os serviços; carregar só aqui evita o ciclo

    return demo.refazer()
