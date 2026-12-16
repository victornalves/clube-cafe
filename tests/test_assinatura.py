"""Assinatura em passos: código por e-mail ou WhatsApp e e-CPF sempre (15/12/2026)."""

from datetime import date, timedelta

import pytest
from sqlalchemy import select

from app.domain.models import EmailSimulado, Evento, TipoEmail
from app.services import assinatura, envelopes
from app.services.erros import ErroDeNegocio
from tests.fabricas import gerar, rascunho


def _com_certificado(u):
    u.certificado_emissor, u.certificado_tipo = 'AC Teste RFB', 'A3'
    u.certificado_validade = date.today() + timedelta(days=200)
    return u


def test_assinar_exige_codigo_confirmado_e_certificado(s, partes):
    r = rascunho(s, partes, com_cpr=False)
    gerar(s, partes, r)
    vendedor = partes['vendedor'].usuario
    with pytest.raises(ErroDeNegocio, match='Confirme o código'):
        assinatura.assinar(s, vendedor, r.id)
    codigo = assinatura.pedir_codigo(s, vendedor, r.id, 'email')
    mensagem = s.scalars(select(EmailSimulado).where(EmailSimulado.tipo == TipoEmail.CODIGO_ASSINATURA)).one()
    assert codigo in mensagem.corpo and mensagem.para_email == vendedor.email and mensagem.canal == 'email'
    with pytest.raises(ErroDeNegocio, match='não confere'):
        assinatura.confirmar_codigo(s, vendedor, r.id, '000000' if codigo != '000000' else '111111')
    assinatura.confirmar_codigo(s, vendedor, r.id, codigo)
    with pytest.raises(ErroDeNegocio, match='e-CPF cadastrado'):
        assinatura.assinar(s, vendedor, r.id)
    _com_certificado(vendedor)
    assinatura.assinar(s, vendedor, r.id)
    assert envelopes.minha_pendente(envelopes.atual(r), partes['vendedor'].id, vendedor.id) is None
    evento = s.scalars(select(Evento).where(Evento.tipo == 'assinatura')).one()
    assert 'com código por e-mail e e-CPF' in evento.descricao
    assert evento.dados['evidencias']['certificado']['emissor'] == 'AC Teste RFB'


def test_codigo_por_whatsapp_precisa_de_celular_e_tentativas_acabam(s, partes):
    r = rascunho(s, partes, com_cpr=False)
    gerar(s, partes, r)
    comprador = partes['comprador'].usuario
    with pytest.raises(ErroDeNegocio, match='celular'):
        assinatura.pedir_codigo(s, comprador, r.id, 'whatsapp')
    assinatura.cadastrar_celular(s, comprador, '(35) 99876-5432')
    codigo = assinatura.pedir_codigo(s, comprador, r.id, 'whatsapp')
    errado = '000000' if codigo != '000000' else '111111'
    for _ in range(assinatura.TENTATIVAS):
        with pytest.raises(ErroDeNegocio):
            assinatura.confirmar_codigo(s, comprador, r.id, errado)
    with pytest.raises(ErroDeNegocio, match='esgotadas'):
        assinatura.confirmar_codigo(s, comprador, r.id, codigo)


def test_certificado_vencido_nao_assina(s, partes):
    r = rascunho(s, partes, com_cpr=False)
    gerar(s, partes, r)
    vendedor = _com_certificado(partes['vendedor'].usuario)
    vendedor.certificado_validade = date.today() - timedelta(days=1)
    assinatura.confirmar_codigo(s, vendedor, r.id, assinatura.pedir_codigo(s, vendedor, r.id, 'email'))
    with pytest.raises(ErroDeNegocio, match='venceu'):
        assinatura.assinar(s, vendedor, r.id)
    with pytest.raises(ErroDeNegocio, match='já venceu'):
        assinatura.cadastrar_certificado(s, vendedor, 'AC X', 'A1', date.today() - timedelta(days=1))
    assinatura.cadastrar_certificado(s, vendedor, 'AC X', 'A1', date.today() + timedelta(days=30))
    assinatura.assinar(s, vendedor, r.id)
