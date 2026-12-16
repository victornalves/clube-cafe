"""Refazer a base pela tela: só backoffice, só com a demonstração ligada, e só com a confirmação digitada."""

import pytest

from app.config import config
from app.domain.models import Papel
from app.services import demonstracao
from app.services.erros import AcessoNegado, ErroDeNegocio
from tests import fabricas


def test_refazer_exige_backoffice_demonstracao_e_confirmacao(s, monkeypatch):
    operador = fabricas.usuario(s, papel=Papel.OPERADOR)
    membro = fabricas.usuario(s)
    monkeypatch.setattr(config(), 'login_demo', True)
    with pytest.raises(AcessoNegado):
        demonstracao.refazer(membro, 'APAGAR')
    with pytest.raises(ErroDeNegocio, match='Digite APAGAR'):
        demonstracao.refazer(operador, 'apagar tudo')
    monkeypatch.setattr(config(), 'login_demo', False)
    assert not demonstracao.disponivel()
    with pytest.raises(AcessoNegado):
        demonstracao.refazer(operador, 'APAGAR')
