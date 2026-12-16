from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest

from app.domain.estados import Estado
from app.domain.models import EmailSimulado, Papel
from app.services import b3, emails, envelopes, liquidacao
from app.services.adesao import Arquivo
from app.services.erros import ErroDeNegocio, NaoEncontrado
from app.services.liquidacao import DadosEntrega, DadosPagamento
from tests import fabricas
from tests.fabricas import como, gerar, membro, rascunho

HOJE = date.today()
RECIBO = Arquivo('recibo.pdf', 'application/pdf', b'%PDF-1.4 recibo')


def registrado(s, partes, mes=HOJE.month, ano=HOJE.year, **objeto):
    r = rascunho(s, partes, entrega_mes=mes, entrega_ano=ano, **objeto)
    assert gerar(s, partes, r) == []
    for quem in ('vendedor', 'comprador'):
        envelopes.assinar(s, partes[quem].usuario, r.id)
    b3.processar_assinados(s)
    assert r.estado == Estado.REGISTRADO
    return r


def entrega(r, **kwargs) -> DadosEntrega:
    return DadosEntrega(**{**dict(entregue_em=HOJE, sacas=r.sacas, recibo='RA-2026/0915', arquivo=RECIBO), **kwargs})


def entregar(s, partes, r):
    return liquidacao.informar_entrega(s, partes['vendedor'].usuario, r.id, entrega(r))


def pagar(s, partes, r, valor):
    return liquidacao.confirmar_pagamento(s, partes['vendedor'].usuario, r.id, DadosPagamento(Decimal(valor), HOJE))


def test_caminho_feliz_ate_a_baixa_na_b3(s, partes):
    r = registrado(s, partes)
    entregar(s, partes, r)
    assert r.estado == Estado.ENTREGUE and r.sacas_entregues == r.sacas
    assert r.comprovantes[0].tipo == 'recibo_entrega'

    pagar(s, partes, r, r.valor_total)
    assert r.estado == Estado.PAGO

    liquidacao.confirmar_liquidacao(s, partes['comprador'].usuario, r.id)
    assert r.estado == Estado.PAGO and liquidacao.faltam_confirmar(r) == [partes['vendedor']]
    liquidacao.confirmar_liquidacao(s, partes['vendedor'].usuario, r.id)
    assert r.estado == Estado.LIQUIDADO

    assert b3.processar_liquidados(s) == 1
    assert r.estado == Estado.BAIXADO and r.baixado_em is not None
    tipos = [e.tipo for e in envelopes.linha_do_tempo(s, partes['vendedor'].usuario, r.id)]
    assert tipos[-6:] == ['informar_entrega', 'confirmar_pagamento', 'liquidacao_confirmada',
                          'liquidacao_confirmada', 'liquidar', 'baixar_b3']  # fmt: skip


def test_entrega_so_pelo_vendedor_e_no_mes_combinado(s, partes):
    proximo = HOJE.replace(day=1) + timedelta(days=32)
    futuro = registrado(s, partes, mes=proximo.month, ano=proximo.year)
    with pytest.raises(ErroDeNegocio, match='a partir de'):
        entregar(s, partes, futuro)

    r = registrado(s, partes)
    with pytest.raises(ErroDeNegocio, match='Só o vendedor'):
        liquidacao.informar_entrega(s, partes['comprador'].usuario, r.id, entrega(r))
    with pytest.raises(ErroDeNegocio, match='não no futuro'):
        liquidacao.informar_entrega(s, partes['vendedor'].usuario, r.id, entrega(r, entregue_em=HOJE + timedelta(1)))
    with pytest.raises(ErroDeNegocio, match='Entrega parcial'):
        liquidacao.informar_entrega(s, partes['vendedor'].usuario, r.id, entrega(r, sacas=r.sacas - 1))
    with pytest.raises(ErroDeNegocio, match='Anexe o recibo'):
        liquidacao.informar_entrega(s, partes['vendedor'].usuario, r.id, entrega(r, arquivo=None))
    assert r.estado == Estado.REGISTRADO


def test_pagamento_parcial_deixa_saldo(s, partes):
    r = registrado(s, partes)
    entregar(s, partes, r)
    metade = r.valor_total / 2
    pagar(s, partes, r, metade)
    assert r.estado == Estado.ENTREGUE and liquidacao.saldo(r) == r.valor_total - metade
    with pytest.raises(ErroDeNegocio, match='passa do saldo'):
        pagar(s, partes, r, r.valor_total)
    pagar(s, partes, r, liquidacao.saldo(r))
    assert r.estado == Estado.PAGO and len(r.pagamentos) == 2


def _com_adiantamento(s):
    from app.services import parametros

    parametros.obter(s).pagamento_adiantado = True  # escondido por padrão (15/12/2026)


def test_adiantamento_escondido_e_ignorado(s, partes):
    r = registrado(s, partes, adiantamento='total')
    assert not r.pagamento_adiantado


def test_pagamento_adiantado_pula_a_etapa(s, partes):
    _com_adiantamento(s)
    r = registrado(s, partes, adiantamento='total')
    entregar(s, partes, r)
    assert r.estado == Estado.PAGO


def test_liquidacao_so_por_quem_assina_e_uma_vez_por_parte(s, partes):
    empresa = membro(s, pj=True, assinam=2, operam=1)
    um, dois, analista = (v.usuario for v in empresa.vinculos)
    partes['comprador'] = empresa
    r = rascunho(s, partes, entrega_mes=HOJE.month, entrega_ano=HOJE.year)
    gerar(s, partes, r)
    for pessoa, m in ((partes['vendedor'].usuario, partes['vendedor']), (um, empresa), (dois, empresa)):
        envelopes.assinar(s, como(pessoa, m), r.id)
    b3.processar_assinados(s)
    entregar(s, partes, r)
    pagar(s, partes, r, r.valor_total)

    with pytest.raises(ErroDeNegocio, match='Só quem assina'):
        liquidacao.confirmar_liquidacao(s, como(analista, empresa), r.id)
    liquidacao.confirmar_liquidacao(s, como(um, empresa), r.id)  # aceite simples: um só pela empresa
    with pytest.raises(ErroDeNegocio, match='já confirmou'):
        liquidacao.confirmar_liquidacao(s, como(dois, empresa), r.id)
    # O vendedor é avisado de que falta ele
    aviso = [e for e in emails.do_registro(s, r.id) if 'confirme a liquidação' in e.assunto]
    assert [e.para_email for e in aviso] == [partes['vendedor'].usuario.email]


def test_baixa_espera_a_b3_voltar(s, partes):
    operador = fabricas.usuario(s, papel=Papel.OPERADOR)
    r = registrado(s, partes)
    entregar(s, partes, r)
    pagar(s, partes, r, r.valor_total)
    for quem in ('vendedor', 'comprador'):
        liquidacao.confirmar_liquidacao(s, partes[quem].usuario, r.id)
    b3.definir_modo_simulador(s, operador, 'indisponivel')
    agora = datetime.now(UTC)
    assert b3.processar_liquidados(s, agora) == 0
    assert b3.processar_liquidados(s, agora + timedelta(seconds=10)) == 0  # não insiste antes de um minuto
    b3.definir_modo_simulador(s, operador, 'sucesso')
    assert b3.processar_liquidados(s, agora + timedelta(minutes=2)) == 1
    assert r.estado == Estado.BAIXADO


def test_comprovante_so_para_quem_ve_o_registro(s, partes):
    r = registrado(s, partes)
    entregar(s, partes, r)
    c = r.comprovantes[0]
    assert liquidacao.comprovante(s, partes['comprador'].usuario, c.id).conteudo.startswith(b'%PDF')
    with pytest.raises(NaoEncontrado):
        liquidacao.comprovante(s, partes['estranho'].usuario, c.id)
    assert s.query(EmailSimulado).filter_by(registro_id=r.id).count() > 0


def test_adiantamento_parcial_abate_do_saldo(s, partes):
    from app.services import liquidacao

    _com_adiantamento(s)
    r = registrado(s, partes, adiantamento='parcial', valor_adiantado=Decimal(1_000_000))
    assert r.pagamento_adiantado and not r.adiantamento_total
    assert liquidacao.saldo(r) == r.valor_total - Decimal(1_000_000)
