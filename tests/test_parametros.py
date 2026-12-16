import pytest
from sqlalchemy import select

from app.domain.models import Evento, Papel
from app.services import membros, parametros
from app.services.erros import AcessoNegado, ErroDeNegocio
from app.services.membros import TITULAR, DadosMembro, DadosPessoa
from app.services.parametros import DadosParametros
from tests import fabricas


def test_janela_configuravel_pelo_backoffice_com_auditoria(s):
    operador = fabricas.usuario(s, papel=Papel.OPERADOR)
    assert parametros.janela_minutos(s) == 15
    parametros.salvar(s, operador, DadosParametros(30, False, True))
    assert parametros.janela_minutos(s) == 30
    evento = s.scalar(select(Evento).where(Evento.tipo == 'parametros_alterados'))
    assert '15 → 30' in evento.descricao
    with pytest.raises(ErroDeNegocio, match='de 5 a 240'):
        parametros.salvar(s, operador, DadosParametros(2, False, True))


def test_so_o_backoffice_muda_parametros(s):
    with pytest.raises(AcessoNegado):
        parametros.salvar(s, fabricas.pessoa(s), DadosParametros(30, False, True))


def _dados(**kwargs) -> DadosMembro:
    base = dict(
        tipo_pessoa='PF', documento='529.982.247-25', nome='Ana Souza', cidade='Varginha', uf='MG',
        atuacoes=['produtor'], pessoas=[DadosPessoa('Ana Souza', '529.982.247-25', 'ana@teste.com', TITULAR)],
    )  # fmt: skip
    return DadosMembro(**{**base, **kwargs})


def test_emitir_cpr_exige_poder_vender_produzir_e_ter_o_imovel(s):
    operador = fabricas.usuario(s, papel=Papel.OPERADOR)
    with pytest.raises(ErroDeNegocio, match='precisa poder vender'):
        membros.criar(s, operador, _dados(emite_cpr=True, propriedade='Sítio', matricula_imovel='1'))
    with pytest.raises(ErroDeNegocio, match='Só produtor ou cooperativa'):
        membros.criar(s, operador, _dados(atuacoes=['comerciante'], pode_vender=True, emite_cpr=True,
                                          propriedade='Sítio', matricula_imovel='1'))  # fmt: skip
    with pytest.raises(ErroDeNegocio, match='imóvel de produção'):
        membros.criar(s, operador, _dados(pode_vender=True, emite_cpr=True))
    m = membros.criar(s, operador, _dados(pode_vender=True, emite_cpr=True, propriedade='Sítio', matricula_imovel='1'))
    assert m.emite_cpr and m.vinculos[0].perfil.value == 'administrador'


def test_cada_habilitacao_alterada_vai_para_a_auditoria(s):
    operador = fabricas.usuario(s, papel=Papel.OPERADOR)
    m = membros.criar(s, operador, _dados(pode_vender=True))
    membros.editar(s, operador, m.id, _dados(pode_vender=False))
    descricoes = list(s.scalars(select(Evento.descricao).where(Evento.tipo == 'habilitacao_alterada')))
    assert descricoes == ['Ana Souza: habilitado — pode vender', 'Ana Souza: desabilitado — pode vender']
