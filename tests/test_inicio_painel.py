"""Início do membro, painel do backoffice e comunicados (15/12/2026)."""

import pytest
from sqlalchemy import select

from app.domain.estados import Estado
from app.domain.models import EmailSimulado, Evento, Papel, TipoEmail
from app.services import comunicados, envelopes, inicio, painel
from app.services.erros import AcessoNegado, ErroDeNegocio
from tests import fabricas
from tests.fabricas import gerar, rascunho


def test_inicio_lista_a_assinatura_pendente_com_o_prazo(s, partes):
    r = rascunho(s, partes, com_cpr=False)
    gerar(s, partes, r)
    comprador = partes['comprador'].usuario
    itens = inicio.pendencias(s, comprador)
    assert [i.titulo for i in itens] == [f'Assinar {r.numero}']
    assert itens[0].urgente and itens[0].expira_em == envelopes.atual(r).expira_em
    assert itens[0].link == f'/registros/{r.id}/assinar'
    envelopes.assinar(s, comprador, r.id)
    assert inicio.pendencias(s, comprador) == []


def test_resumo_so_com_os_registros_do_proprio_membro(s, partes):
    r = rascunho(s, partes, com_cpr=False)
    gerar(s, partes, r)
    envelopes.assinar(s, partes['vendedor'].usuario, r.id)
    envelopes.assinar(s, partes['comprador'].usuario, r.id)
    assert r.estado == Estado.REGISTRADO
    resumo = inicio.resumo(s, partes['vendedor'].usuario)
    assert (resumo.em_vigor, resumo.pelo_clube, resumo.pela_b3, resumo.sacas_em_aberto) == (1, 1, 0, 2000)
    assert inicio.resumo(s, partes['estranho'].usuario).em_vigor == 0


def test_painel_conta_registros_e_pede_acao(s, partes):
    operador = fabricas.usuario(s, papel=Papel.OPERADOR)
    r = rascunho(s, partes, com_cpr=False)
    gerar(s, partes, r)
    envelopes.assinar(s, partes['vendedor'].usuario, r.id)
    envelopes.assinar(s, partes['comprador'].usuario, r.id)
    p = painel.montar(s, operador)
    assert p.pelo_clube >= 1 and p.vigentes >= 1
    assert len(p.por_mes) == 12 and sum(c for _, _, c in p.por_mes) >= 1
    with pytest.raises(AcessoNegado):
        painel.montar(s, partes['vendedor'].usuario)


def test_aviso_publicado_lido_e_retirado_com_auditoria(s, partes):
    operador = fabricas.usuario(s, papel=Papel.OPERADOR)
    membro = partes['comprador'].usuario
    with pytest.raises(ErroDeNegocio, match='título e texto'):
        comunicados.publicar(s, operador, '', 'x')
    aviso = comunicados.publicar(s, operador, 'Reunião do comitê', 'Dia 20, às 10h.', importante=True)
    [item] = [a for a in comunicados.avisos_ativos(s, membro) if a.aviso.id == aviso.id]
    assert not item.lido
    comunicados.marcar_aviso_lido(s, membro, aviso.id)
    comunicados.marcar_aviso_lido(s, membro, aviso.id)  # duas vezes não duplica
    assert comunicados.leituras(s, aviso.id) == 1
    comunicados.retirar(s, operador, aviso.id)
    assert aviso.id not in [a.aviso.id for a in comunicados.avisos_ativos(s, membro)]
    tipos = set(s.scalars(select(Evento.tipo).where(Evento.entidade == 'aviso_clube')))
    assert tipos == {'aviso_publicado', 'aviso_retirado'}
    with pytest.raises(AcessoNegado):
        comunicados.publicar(s, membro, 'x', 'y')
    # A tela do backoffice lê quem publicou depois de fechar a sessão
    s.expire_all()
    publicados = comunicados.listar_avisos(s, operador)
    s.expunge_all()
    assert publicados[0].publicado_por.nome == operador.nome


def test_notificacao_so_de_quem_recebeu(s, partes):
    from datetime import UTC, datetime

    dono, outro = partes['vendedor'].usuario, partes['comprador'].usuario
    email = EmailSimulado(criado_em=datetime.now(UTC), para_nome=dono.nome, para_email=dono.email, assunto='Oi',
                          corpo='Texto', tipo=TipoEmail.REGISTRO_ASSINADO)  # fmt: skip
    s.add(email)
    s.flush()
    antes = inicio.avisos_nao_lidos(s, dono)
    with pytest.raises(ErroDeNegocio):
        comunicados.marcar_lida(s, outro, email.id)
    comunicados.marcar_lida(s, dono, email.id)
    assert inicio.avisos_nao_lidos(s, dono) == antes - 1
    comunicados.marcar_todas_lidas(s, dono)
    assert inicio.avisos_nao_lidos(s, dono) == 0


def test_texto_do_prazo_legal_tambem_depois_de_vencido():
    from app.domain.formatos import prazo_legal

    assert prazo_legal(4) == 'Restam 4 dias úteis'
    assert prazo_legal(1) == 'Resta 1 dia útil'
    assert prazo_legal(0) == 'Prazo legal vence hoje'
    assert prazo_legal(-1) == 'Prazo legal vencido há 1 dia útil'
    assert prazo_legal(-20) == 'Prazo legal vencido há 20 dias úteis'
