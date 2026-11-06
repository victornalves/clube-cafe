from datetime import date, timedelta
from decimal import Decimal

import pytest

from app.domain.estados import Estado
from app.domain.models import Papel, TipoDocumento
from app.services import b3, documentos, emails, envelopes, liquidacao, ocorrencias, pedidos
from app.services.erros import ErroDeNegocio
from app.services.pedidos import DadosPedido
from tests import fabricas
from tests.fabricas import como, gerar, membro, rascunho
from tests.test_liquidacao import HOJE, entregar, registrado

DAQUI_A_3_MESES = HOJE.replace(day=1) + timedelta(days=95)


def daqui(meses: int) -> date:
    d = HOJE.replace(day=1)
    for _ in range(meses):
        d = (d + timedelta(days=32)).replace(day=1)
    return d


def futuro(s, partes, meses=3):
    d = daqui(meses)
    return registrado(s, partes, mes=d.month, ano=d.year)


def aceitar_e_assinar(s, partes, p, *quem):
    pedidos.responder(s, partes['comprador'].usuario, p.id, aceitar=True)
    for q in quem or ('vendedor', 'comprador'):
        pedidos.assinar(s, partes[q].usuario, p.id)


def test_ajuste_de_prazo_armazem_e_quantidade(s, partes):
    r = futuro(s, partes)
    novo = daqui(4)
    p = pedidos.propor(
        s, partes['vendedor'].usuario, r.id,
        DadosPedido('ajuste', 'Chuva atrasou a colheita', entrega_mes=novo.month, entrega_ano=novo.year,
                    regiao='Sul de Minas', armazem='Armazéns Gerais Três Pontas', sacas=2050),
    )  # fmt: skip
    assert p.numero.startswith('ADT-') and p.situacao == 'aguardando_resposta'
    assert [e.para_email for e in emails.do_registro(s, r.id) if p.numero in e.assunto] == [
        partes['comprador'].usuario.email
    ]
    with pytest.raises(ErroDeNegocio, match='outra parte'):
        pedidos.responder(s, partes['vendedor'].usuario, p.id, aceitar=True)

    pedidos.responder(s, partes['comprador'].usuario, p.id, aceitar=True)
    assert p.situacao == 'em_assinatura'
    assert [d.tipo for d in p.envelope.documentos] == [TipoDocumento.ADITIVO]
    pedidos.assinar(s, partes['vendedor'].usuario, p.id)
    assert r.entrega_mes != novo.month  # só vale com todas as assinaturas
    pedidos.assinar(s, partes['comprador'].usuario, p.id)
    assert p.situacao == 'assinado'
    assert (r.entrega_mes, r.armazem, r.sacas) == (novo.month, 'Armazéns Gerais Três Pontas', 2050)
    assert r.armazem_credenciado.nome == 'Armazéns Gerais Três Pontas'
    assert r.estado == Estado.REGISTRADO


def test_ajuste_valida_o_que_muda(s, partes):
    r = futuro(s, partes)
    vendedor = partes['vendedor'].usuario
    with pytest.raises(ErroDeNegocio, match='até 5%'):
        pedidos.propor(s, vendedor, r.id, DadosPedido('ajuste', sacas=2200))
    with pytest.raises(ErroDeNegocio, match='Mude pelo menos'):
        pedidos.propor(s, vendedor, r.id, DadosPedido('ajuste'))
    antes = daqui(1)
    with pytest.raises(ErroDeNegocio, match='liquidação antecipada'):
        pedidos.propor(s, vendedor, r.id, DadosPedido('ajuste', entrega_mes=antes.month, entrega_ano=antes.year))


def test_antecipacao_e_recusa(s, partes):
    r = futuro(s, partes)
    antes = daqui(1)
    p = pedidos.propor(s, partes['vendedor'].usuario, r.id,
                       DadosPedido('antecipacao', 'Colheita adiantada', entrega_mes=antes.month, entrega_ano=antes.year))  # fmt: skip
    with pytest.raises(ErroDeNegocio, match='pedido em andamento'):
        pedidos.propor(
            s,
            partes['comprador'].usuario,
            r.id,
            DadosPedido('distrato', preco_referencia=Decimal(1), quem_paga='ninguem'),
        )
    pedidos.responder(s, partes['comprador'].usuario, p.id, aceitar=False, motivo_recusa='Sem espaço no armazém agora')
    assert p.situacao == 'recusado' and r.entrega_mes == daqui(3).month
    # Recusado, outro pedido pode ser feito
    pedidos.propor(
        s, partes['comprador'].usuario, r.id, DadosPedido('distrato', preco_referencia=Decimal(1), quem_paga='ninguem')
    )


def test_antecipar_no_mes_de_entrega_nao_vale(s, partes):
    r = registrado(s, partes)  # entrega neste mês
    with pytest.raises(ErroDeNegocio, match='não há o que antecipar'):
        pedidos.propor(s, partes['vendedor'].usuario, r.id, DadosPedido('antecipacao', entrega_mes=1, entrega_ano=2026))


def test_quem_propos_cancela(s, partes):
    r = futuro(s, partes)
    p = pedidos.propor(s, partes['vendedor'].usuario, r.id, DadosPedido('ajuste', sacas=2010))
    with pytest.raises(ErroDeNegocio, match='Só quem propôs'):
        pedidos.cancelar(s, partes['comprador'].usuario, p.id)
    pedidos.cancelar(s, partes['vendedor'].usuario, p.id)
    assert p.situacao == 'cancelado' and r.pedido_aberto() is None


def test_troca_do_comprador_com_quem_entra_assinando(s, partes):
    r = futuro(s, partes)
    sai = partes['comprador']
    entra = membro(s, pj=True, assinam=1)
    p = pedidos.propor(s, partes['vendedor'].usuario, r.id, DadosPedido('troca_partes', entra_membro_id=entra.id))
    pedidos.responder(s, sai.usuario, p.id, aceitar=True)
    assert {a.membro_id for a in p.envelope.assinaturas} == {partes['vendedor'].id, sai.id, entra.id}
    # Quem entra já enxerga o registro para assinar
    assert envelopes.situacao_para_o_membro(r, entra.id, entra.usuario.id) == 'Registrado'
    for pessoa, m in ((partes['vendedor'].usuario, partes['vendedor']), (sai.usuario, sai), (entra.usuario, entra)):
        pedidos.assinar(s, como(pessoa, m), p.id)
    assert r.comprador_id == entra.id and p.situacao == 'assinado'
    # Quem saiu continua vendo o histórico
    from app.services import registros

    assert registros.obter(s, como(sai.usuario, sai), r.id) == r


def test_distrato_baixa_a_cpr(s, partes):
    r = futuro(s, partes)
    p = pedidos.propor(
        s, partes['vendedor'].usuario, r.id,
        DadosPedido('distrato', 'Quebra de safra', preco_referencia=Decimal(1500), quem_paga='vendedor'),
    )  # fmt: skip
    assert p.numero.startswith('DST-')
    assert Decimal(p.dados['valor']) == (Decimal(1500) - r.preco_saca).copy_abs() * r.sacas
    aceitar_e_assinar(s, partes, p)
    assert r.estado == Estado.DISTRATADO and r.baixado_em is None
    assert b3.processar_liquidados(s) == 1
    assert r.baixado_em is not None and r.estado == Estado.DISTRATADO
    pdf, nome = documentos.obter_pdf(s, partes['comprador'].usuario, p.envelope.documentos[0].id)
    assert nome == f'Distrato {p.numero}.pdf' and pdf.pdf.startswith(b'%PDF')


def test_so_quem_assina_responde(s, partes):
    empresa = membro(s, pj=True, assinam=1, operam=1)
    _, analista = (v.usuario for v in empresa.vinculos)
    partes['comprador'] = empresa
    d = daqui(3)
    r = rascunho(s, partes, entrega_mes=d.month, entrega_ano=d.year)
    gerar(s, partes, r)
    envelopes.assinar(s, partes['vendedor'].usuario, r.id)
    envelopes.assinar(s, empresa.usuario, r.id)
    b3.processar_assinados(s)
    p = pedidos.propor(s, partes['vendedor'].usuario, r.id, DadosPedido('ajuste', sacas=2010))
    with pytest.raises(ErroDeNegocio, match='Só quem assina'):
        pedidos.responder(s, como(analista, empresa), p.id, aceitar=True)


def test_ocorrencia_trava_o_contrato_ate_o_backoffice_encerrar(s, partes):
    operador = fabricas.usuario(s, papel=Papel.OPERADOR)
    r = registrado(s, partes)
    entregar(s, partes, r)
    with pytest.raises(ErroDeNegocio, match='Escolha o que aconteceu'):
        ocorrencias.abrir(s, partes['vendedor'].usuario, r.id, 'sem_entrega', 'O comprador sumiu desde a entrega')
    o = ocorrencias.abrir(s, partes['vendedor'].usuario, r.id, 'pagamento_nao_recebido',
                          'Entreguei e até hoje não recebi o pagamento combinado.')  # fmt: skip
    assert (
        envelopes.situacao_para_o_membro(r, partes['comprador'].id, partes['comprador'].usuario.id) == 'Em ocorrência'
    )
    with pytest.raises(ErroDeNegocio, match='ocorrência aberta'):
        liquidacao.confirmar_pagamento(
            s, partes['vendedor'].usuario, r.id, liquidacao.DadosPagamento(r.valor_total, HOJE)
        )
    assert o in ocorrencias.abertas(s, operador)
    ocorrencias.encerrar(s, operador, o.id, 'Acordo: o comprador paga até sexta-feira.')
    assert r.ocorrencia_aberta() is None
    liquidacao.confirmar_pagamento(s, partes['vendedor'].usuario, r.id, liquidacao.DadosPagamento(r.valor_total, HOJE))
    assert r.estado == Estado.PAGO


def test_ocorrencia_antes_do_mes_de_entrega_nao_cabe(s, partes):
    r = futuro(s, partes)
    with pytest.raises(ErroDeNegocio, match='Antes do mês de entrega'):
        ocorrencias.abrir(s, partes['comprador'].usuario, r.id, 'sem_entrega', 'Ainda nem chegou o mês, mas...')
