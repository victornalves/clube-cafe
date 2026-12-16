from pathlib import Path

from nicegui import app, ui

from app.config import config
from app.db import sessao
from app.services import adesao, b3, envelopes

# Importados pelo efeito colateral: cada módulo registra as próprias páginas
from app.ui import login  # noqa: F401
from app.ui.backoffice import (  # noqa: F401
    acessos,
    auditoria,
    painel,
    pendencias,
    pessoas,
    propostas,
)
from app.ui.backoffice import armazens as backoffice_armazens  # noqa: F401
from app.ui.backoffice import membros as backoffice_membros  # noqa: F401
from app.ui.backoffice import registros as backoffice_registros  # noqa: F401
from app.ui.membro import (
    assinar,  # noqa: F401
    conta,  # noqa: F401
    registro,  # noqa: F401
    termos,  # noqa: F401
)
from app.ui.membro import paginas as membro  # noqa: F401
from app.ui.publico import adesao as publico_adesao  # noqa: F401
from app.ui.publico import caixa as publico_caixa  # noqa: F401

STATIC = Path(__file__).parent / 'static'
app.add_static_files('/static', STATIC)


def expirar_janelas():
    with sessao() as s:
        envelopes.expirar_vencidos(s)


def expirar_propostas():
    with sessao() as s:
        adesao.expirar_vencidas(s)


def enviar_a_b3():
    with sessao() as s:
        b3.processar_assinados(s)


def baixar_na_b3():
    with sessao() as s:
        b3.processar_liquidados(s)


app.timer(10, expirar_janelas)
app.timer(5, enviar_a_b3)
app.timer(5, baixar_na_b3)
app.timer(60, expirar_propostas)

if __name__ in {'__main__', '__mp_main__'}:
    ui.run(
        title='Clube do Café',
        host=config().host,
        port=config().porta,
        favicon=STATIC / 'favicon.png',
        language='pt-BR',
        storage_secret=config().storage_secret,
        show=False,
        reload=not config().producao,
    )
