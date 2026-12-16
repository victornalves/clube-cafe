"""Pedidos de acesso: o administrador pede, o backoffice sempre decide (15/12/2026)."""

import pytest
from sqlalchemy import select

from app.domain.models import EmailSimulado, Evento, Papel, PerfilVinculo, TipoEmail
from app.services import acessos, adesao
from app.services.acessos import DadosInclusao
from app.services.erros import AcessoNegado, ErroDeNegocio
from tests import fabricas


def _empresa(s):
    m = fabricas.membro(s, pj=True, assinam=1, operam=1)
    admin, analista = m.vinculos
    admin.perfil = PerfilVinculo.ADMINISTRADOR
    analista.usuario.membro_ativo_id = m.id
    return m, admin.usuario, analista


def test_admin_pede_inclusao_e_o_backoffice_aprova(s):
    m, admin, _ = _empresa(s)
    operador = fabricas.usuario(s, papel=Papel.OPERADOR)
    cpf = fabricas.cpf_valido(7001)
    pedido = acessos.pedir_inclusao(s, admin, DadosInclusao('Nova Pessoa', cpf, 'nova@teste.com', 'Compradora', True))
    assert pedido.situacao == 'aguardando' and len(m.vinculos) == 2
    with pytest.raises(ErroDeNegocio, match='Já existe um pedido'):
        acessos.pedir_inclusao(s, admin, DadosInclusao('Nova Pessoa', cpf, 'nova@teste.com', 'Compradora'))
    acessos.aprovar(s, operador, pedido.id)
    nova = next(v for v in m.vinculos if v.usuario.cpf == cpf)
    assert nova.assina and nova.termos_aceitos_em is None
    assert adesao.precisa_assinar_termos(s, nova.usuario)  # aceita os termos no primeiro acesso
    convite = s.scalar(select(EmailSimulado).where(EmailSimulado.para_email == 'nova@teste.com'))
    assert convite.tipo == TipoEmail.CADASTRO_CONVITE
    assert (
        s.scalar(select(EmailSimulado).where(EmailSimulado.tipo == TipoEmail.ACESSO_DECIDIDO)).para_email == admin.email
    )
    with pytest.raises(ErroDeNegocio, match='já foi decidido'):
        acessos.recusar(s, operador, pedido.id, 'x')
    # A tela lê quem pediu depois de fechar a sessão
    s.expire_all()
    meus = acessos.do_membro(s, admin)
    s.expunge_all()
    assert meus[0].pedido_por.nome == admin.nome


def test_quem_nao_administra_nao_pede(s):
    _, _, analista = _empresa(s)
    with pytest.raises(AcessoNegado):
        acessos.pedir_inclusao(s, analista.usuario, DadosInclusao('X', fabricas.cpf_valido(7002), 'x@t.com', 'X'))


def test_saida_nao_deixa_o_membro_sem_administrador(s):
    m, admin, analista = _empresa(s)
    operador = fabricas.usuario(s, papel=Papel.OPERADOR)
    meu = next(v for v in m.vinculos if v.usuario_id == admin.id)
    with pytest.raises(ErroDeNegocio, match='ao menos um administrador'):
        acessos.pedir_saida(s, admin, meu.id)
    pedido = acessos.pedir_saida(s, admin, analista.id, 'Saiu da empresa')
    acessos.aprovar(s, operador, pedido.id)
    assert [v.usuario_id for v in m.vinculos] == [admin.id]


def test_recusa_exige_motivo_e_fica_na_auditoria(s):
    _, admin, _ = _empresa(s)
    operador = fabricas.usuario(s, papel=Papel.OPERADOR)
    pedido = acessos.pedir_inclusao(s, admin, DadosInclusao('Y', fabricas.cpf_valido(7003), 'y@t.com', 'Analista'))
    with pytest.raises(ErroDeNegocio, match='motivo'):
        acessos.recusar(s, operador, pedido.id, '')
    acessos.recusar(s, operador, pedido.id, 'Sem procuração')
    assert pedido.situacao == 'recusado'
    tipos = list(s.scalars(select(Evento.tipo).where(Evento.tipo.like('acesso_%')).order_by(Evento.id)))
    assert tipos == ['acesso_pedido', 'acesso_recusado']
