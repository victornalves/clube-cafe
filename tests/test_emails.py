"""O e-mail como sairia de verdade, e a mensagem de WhatsApp do código (16/12/2026)."""

import pytest

from app.config import config
from app.domain.models import TipoEmail
from app.services import emails
from app.services.erros import AcessoNegado, NaoEncontrado


def _email(s, **kwargs):
    base = dict(para_nome='Gabriela Carvalho', para_email='gabriela@teste.com', assunto='PROP-1: assine',
                corpo='Primeira linha.\nSegunda linha <com tag>.', link='/adesao/assinar/abc',
                rotulo_link='Abrir a proposta e assinar')  # fmt: skip
    return emails.enviar(s, kwargs.pop('tipo', TipoEmail.ADESAO_ASSINATURA), **{**base, **kwargs})


def test_email_tem_marca_saudacao_paragrafos_e_botao(s):
    html = emails.renderizar(_email(s), 'http://clube.test/')
    assert 'http://clube.test/static/simbolo.png' in html
    assert 'Olá, Gabriela,' in html
    assert 'Primeira linha.' in html and 'Segunda linha &lt;com tag&gt;.' in html  # texto escapado
    assert 'href="http://clube.test/adesao/assinar/abc"' in html and 'Abrir a proposta e assinar' in html
    assert 'Adesão · pedido de assinatura' in html
    # Na caixa simulada, o botão passa pelo login de demonstração
    assert 'href="/emails/1/abrir"' in emails.renderizar(_email(s), 'http://clube.test/', cta_url='/emails/1/abrir')


def test_codigo_em_destaque_e_whatsapp_como_conversa(s):
    codigo = _email(s, tipo=TipoEmail.CODIGO_ASSINATURA, assunto='Código de assinatura: 123456',
                    corpo='Seu código é 123456. Vale por 10 minutos.', link=None)  # fmt: skip
    html = emails.renderizar(codigo, 'http://clube.test')
    assert '>123456<' in html and 'Se o botão não abrir' not in html
    zap = _email(s, tipo=TipoEmail.CODIGO_ASSINATURA, assunto='WhatsApp para (35) •••••-7746: código 654321',
                 corpo='Seu código é 654321.')  # fmt: skip
    zap.canal = 'whatsapp'
    assert emails.destino_whatsapp(zap) == '(35) •••••-7746'
    html = emails.renderizar(zap, 'http://clube.test')
    assert 'Conta comercial' in html and '654321' in html and '(35) •••••-7746' in html


def test_mensagem_so_com_login_demo(s, monkeypatch):
    email = _email(s)
    monkeypatch.setattr(config(), 'login_demo', True)
    assert emails.obter(s, email.id) is email
    with pytest.raises(NaoEncontrado):
        emails.obter(s, email.id + 1000)
    monkeypatch.setattr(config(), 'login_demo', False)
    with pytest.raises(AcessoNegado):
        emails.obter(s, email.id)
