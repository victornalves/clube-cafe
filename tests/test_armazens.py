from datetime import date

import pytest

from app.domain.estados import Estado
from app.domain.models import Papel, SituacaoArmazem
from app.services import armazens, registros
from app.services.armazens import DadosArmazem
from app.services.erros import AcessoNegado, ErroDeNegocio
from tests import fabricas
from tests.fabricas import gerar, rascunho


def dados(**kwargs) -> DadosArmazem:
    base = dict(
        nome='Armazém Geral Garça',
        razao_social='Armazém Geral Garça Ltda',
        cnpj=fabricas.cnpj_valido(55501),
        regiao='Alta Paulista',
        cidade='Garça',
        uf='sp',
        capacidade_sacas=30_000,
    )
    return DadosArmazem(**{**base, **kwargs})


@pytest.fixture
def operador(s):
    return fabricas.usuario(s, papel=Papel.OPERADOR)


def test_credenciar_abre_regiao_nova_no_formulario(s, operador):
    a = armazens.credenciar(s, operador, dados())
    assert (a.situacao, a.uf, a.credenciado_em) == (SituacaoArmazem.ATIVO, 'SP', date.today())
    assert armazens.ativos_por_regiao(s)['Alta Paulista'] == ['Armazém Geral Garça']
    assert 'Alta Paulista' in armazens.regioes(s)


@pytest.mark.parametrize(
    ('mudanca', 'mensagem'),
    [
        (dict(nome='Armazéns Gerais de Garça e Região Alta Paulista'), 'até 35 caracteres'),
        (dict(cnpj='11.111.111/1111-11'), 'CNPJ inválido'),
        (dict(nome='armazéns gerais varginha'), 'Já existe armazém com este nome'),
        (dict(cnpj='31.408.520/0001-61'), 'Já existe armazém com este CNPJ'),
        (dict(regiao=' '), 'Informe a região'),
    ],
)
def test_validacao(s, operador, mudanca, mensagem):
    with pytest.raises(ErroDeNegocio, match=mensagem):
        armazens.credenciar(s, operador, dados(**mudanca))


def test_editar_nao_conflita_consigo_mesmo(s, operador):
    a = armazens.credenciar(s, operador, dados())
    armazens.editar(s, operador, a.id, dados(capacidade_sacas=45_000))
    assert a.capacidade_sacas == 45_000


def test_so_o_backoffice(s):
    membro = fabricas.membro(s).usuario
    with pytest.raises(AcessoNegado):
        armazens.credenciar(s, membro, dados())


def test_suspenso_some_do_formulario_e_barra_o_envelope(s, operador, partes):
    varginha = armazens.ativo_por_nome(s, 'Sul de Minas', 'Armazéns Gerais Varginha')
    r = rascunho(s, partes)
    assert r.armazem_credenciado == varginha

    with pytest.raises(ErroDeNegocio, match='motivo'):
        armazens.suspender(s, operador, varginha.id, '')
    armazens.suspender(s, operador, varginha.id, 'Apólice vencida')
    assert 'Armazéns Gerais Varginha' not in armazens.ativos_por_regiao(s)['Sul de Minas']
    with pytest.raises(ErroDeNegocio, match='Varginha está suspenso'):
        gerar(s, partes, r)
    assert r.estado == Estado.RASCUNHO

    armazens.reativar(s, operador, varginha.id)
    assert gerar(s, partes, r) == []
    assert armazens.registros_com_entrega(s, operador, varginha.id)[0] == r


def test_armazem_fora_do_cadastro_nao_vale(s, partes):
    r = rascunho(s, partes, armazem='Armazém Geral Franca', regiao='Mogiana')  # suspenso no seed
    assert r.armazem_credenciado is None
    assert 'Escolha o armazém de entrega.' in registros.pendencias_objeto(r)


def test_descredenciar_e_credenciar_de_novo(s, operador):
    a = armazens.credenciar(s, operador, dados(credenciado_em=date(2026, 1, 10)))
    armazens.descredenciar(s, operador, a.id, 'Encerrou as atividades')
    assert a.situacao == SituacaoArmazem.DESCREDENCIADO and a.motivo_situacao == 'Encerrou as atividades'
    with pytest.raises(ErroDeNegocio, match='Não dá para suspender'):
        armazens.suspender(s, operador, a.id, 'x')
    armazens.reativar(s, operador, a.id)
    assert a.situacao == SituacaoArmazem.ATIVO and a.credenciado_em == date.today()
