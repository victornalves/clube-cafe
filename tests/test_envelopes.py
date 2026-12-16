from datetime import UTC, date, datetime, timedelta

import pytest
from pypdf import PdfReader
from sqlalchemy import update

from app.domain.estados import Estado
from app.domain.models import DominioB3, PapelNoRegistro, SituacaoEnvelope, TipoDocumento
from app.services import documentos, envelopes, registros
from app.services.erros import ErroDeNegocio, NaoEncontrado
from tests.fabricas import ANO, gerar, rascunho


def test_prevalidacao_barra_e_volta_para_rascunho(s, partes):
    partes['vendedor'].matricula_imovel = None
    r = rascunho(s, partes)
    erros = gerar(s, partes, r)
    assert any('matrícula' in e for e in erros)
    assert r.estado == Estado.RASCUNHO
    assert r.envelopes == []
    assert r.enviado_as_partes_em is None


def test_prevalidacao_barra_produto_fora_do_dominio(s, partes):
    # A lista de domínios é dado: desativar o arábica na tabela basta para a B3 "recusar" o produto
    s.execute(update(DominioB3).where(DominioB3.codigo == 'arabica').values(ativo=False))
    r = rascunho(s, partes)
    assert any('Produto' in e for e in gerar(s, partes, r))


def test_sem_cpr_o_envelope_so_tem_o_contrato_e_registra_no_clube(s, partes):
    from app.domain.models import ViaRegistro
    from app.services import b3

    # A lista de domínios não importa: sem CPR não há pré-validação da B3
    s.execute(update(DominioB3).where(DominioB3.codigo == 'arabica').values(ativo=False))
    r = rascunho(s, partes, com_cpr=False)
    assert r.via == ViaRegistro.CLUBE
    assert gerar(s, partes, r) == []
    envelope = envelopes.atual(r)
    assert [d.tipo for d in envelope.documentos] == [TipoDocumento.CONTRATO]
    assert all(a.documentos == [TipoDocumento.CONTRATO] for a in envelope.assinaturas)
    envelopes.assinar(s, partes['vendedor'].usuario, r.id)
    envelopes.assinar(s, partes['comprador'].usuario, r.id)
    assert r.estado == Estado.REGISTRADO and r.registrado_em is not None and r.numero_controle_b3 is None
    assert b3.processar_assinados(s) == 0


def test_cpr_so_com_vendedor_habilitado(s, partes):
    from app.domain.models import ViaRegistro

    partes['vendedor'].emite_cpr = False
    r = rascunho(s, partes, com_cpr=True)
    assert r.via == ViaRegistro.CLUBE  # pedido ignorado: o vendedor não emite CPR


def test_envelope_com_contrato_e_cpr_assinaveis(s, partes):
    r = rascunho(s, partes, corretor=True)
    assert gerar(s, partes, r) == []
    assert r.estado == Estado.AGUARDANDO_ASSINATURAS
    envelope = envelopes.atual(r)
    assert [d.tipo for d in envelope.documentos] == [TipoDocumento.CONTRATO, TipoDocumento.CPR]
    assert all(d.pdf.startswith(b'%PDF') and len(d.sha256) == 64 for d in envelope.documentos)
    papeis = {a.papel: a.documentos for a in envelope.assinaturas}
    assert papeis[PapelNoRegistro.CORRETOR] == [TipoDocumento.CONTRATO]
    assert papeis[PapelNoRegistro.VENDEDOR] == [TipoDocumento.CONTRATO, TipoDocumento.CPR]
    # A partir daqui as outras partes enxergam o registro
    assert registros.obter(s, partes['comprador'].usuario, r.id) == r


def test_cpr_sai_com_os_dados_do_registro(s, partes):
    r = rascunho(s, partes)
    pdf = documentos.gerar_pdf(TipoDocumento.CPR, r, date.today())
    texto = ''.join(p.extract_text() for p in PdfReader(__import__('io').BytesIO(pdf)).pages)
    assert r.numero in texto
    assert '2.000 sacas de 60 kg' in texto
    assert 'Fazenda Santa Luzia' in texto
    assert f'31/12/{ANO}' in texto


def test_todos_assinam_e_registro_fica_assinado(s, partes):
    r = rascunho(s, partes, corretor=True)
    gerar(s, partes, r)
    for quem in ('comprador', 'vendedor'):
        envelopes.assinar(s, partes[quem].usuario, r.id)
        assert r.estado == Estado.AGUARDANDO_ASSINATURAS
    with pytest.raises(ErroDeNegocio, match='pendente'):
        envelopes.assinar(s, partes['vendedor'].usuario, r.id)
    envelopes.assinar(s, partes['corretor'].usuario, r.id)
    assert r.estado == Estado.ASSINADO
    assert envelopes.atual(r).situacao == SituacaoEnvelope.CONCLUIDO


def test_estranho_nao_assina(s, partes):
    r = rascunho(s, partes)
    gerar(s, partes, r)
    with pytest.raises(NaoEncontrado):
        envelopes.assinar(s, partes['estranho'].usuario, r.id)


def test_janela_expira_e_autor_reabre_com_assinaturas_zeradas(s, partes):
    r = rascunho(s, partes)
    gerar(s, partes, r)
    envelopes.assinar(s, partes['comprador'].usuario, r.id)
    depois = datetime.now(UTC) + timedelta(hours=1)
    assert envelopes.expirar_vencidos(s, depois) >= 1
    assert r.estado == Estado.JANELA_EXPIRADA
    assert envelopes.expirar_vencidos(s, depois) == 0  # idempotente

    with pytest.raises(NaoEncontrado):
        envelopes.reabrir_janela(s, partes['comprador'].usuario, r.id)
    envelopes.reabrir_janela(s, partes['vendedor'].usuario, r.id)
    assert r.estado == Estado.AGUARDANDO_ASSINATURAS
    assert envelopes.atual(r).versao == 2
    assert len(envelopes.atual(r).pendentes()) == 2


def test_assinar_depois_do_prazo_e_recusado(s, partes):
    r = rascunho(s, partes)
    gerar(s, partes, r)
    envelopes.atual(r).expira_em = datetime.now(UTC) - timedelta(seconds=1)
    with pytest.raises(ErroDeNegocio, match='janela'):
        envelopes.assinar(s, partes['comprador'].usuario, r.id)


def test_autor_cancela_so_antes_da_primeira_assinatura(s, partes):
    r = rascunho(s, partes)
    gerar(s, partes, r)
    envelopes.assinar(s, partes['comprador'].usuario, r.id)
    with pytest.raises(ErroDeNegocio, match='backoffice'):
        envelopes.cancelar_envelope(s, partes['vendedor'].usuario, r.id)

    outro = rascunho(s, partes)
    gerar(s, partes, outro)
    envelopes.cancelar_envelope(s, partes['vendedor'].usuario, outro.id)
    assert outro.estado == Estado.CANCELADO


def test_linha_do_tempo_esconde_o_rascunho_da_outra_parte(s, partes):
    partes['vendedor'].matricula_imovel = None
    r = rascunho(s, partes)
    gerar(s, partes, r)  # falha na pré-validação
    partes['vendedor'].matricula_imovel = '14.882'
    gerar(s, partes, r)
    envelopes.assinar(s, partes['comprador'].usuario, r.id)

    do_autor = [e.tipo for e in envelopes.linha_do_tempo(s, partes['vendedor'].usuario, r.id)]
    da_outra_parte = [e.tipo for e in envelopes.linha_do_tempo(s, partes['comprador'].usuario, r.id)]
    assert do_autor == ['registro_criado', 'prevalidacao_falhou', 'prevalidacao_passou', 'assinatura']
    assert da_outra_parte == ['registro_criado', 'prevalidacao_passou', 'assinatura']


def test_selo_diz_de_quem_falta_a_assinatura(s, partes):
    r = rascunho(s, partes, corretor=True)
    gerar(s, partes, r)
    selo = {
        quem: lambda quem=quem: envelopes.situacao_para_o_membro(r, partes[quem].id, partes[quem].usuario.id)
        for quem in partes
    }
    assert selo['vendedor']() == 'Aguardando sua assinatura'

    envelopes.assinar(s, partes['vendedor'].usuario, r.id)
    assert selo['vendedor']() == 'Aguardando o comprador e o corretor'
    assert selo['comprador']() == 'Aguardando sua assinatura'

    envelopes.assinar(s, partes['comprador'].usuario, r.id)
    assert selo['vendedor']() == selo['comprador']() == 'Aguardando o corretor'

    envelopes.assinar(s, partes['corretor'].usuario, r.id)
    assert r.estado == Estado.ASSINADO
    assert {selo[quem]() for quem in partes} == {'Assinado'}


def test_partes_recebem_email_para_assinar_e_quando_assinado(s, partes):
    from app.services import b3, emails

    r = rascunho(s, partes, corretor=True)
    gerar(s, partes, r)
    pedidos = emails.do_registro(s, r.id)
    para = {e.para_email: e for e in pedidos}
    # Todas as partes, inclusive quem criou (o vendedor)
    assert set(para) == {partes[q].usuario.email for q in ('vendedor', 'comprador', 'corretor')}
    assert all(e.link == f'/registros/{r.id}/assinar' and e.assunto == f'Assine o registro {r.numero}' for e in pedidos)
    assert para[partes['vendedor'].usuario.email].corpo.startswith('Você gerou')
    assert 'assina o contrato e a CPR' in para[partes['comprador'].usuario.email].corpo
    assert 'assina o contrato como corretor' in para[partes['corretor'].usuario.email].corpo

    for quem in ('vendedor', 'comprador'):
        envelopes.assinar(s, partes[quem].usuario, r.id)
    assert len(emails.do_registro(s, r.id)) == 3  # ninguém é avisado a cada assinatura, só no fim
    envelopes.assinar(s, partes['corretor'].usuario, r.id)
    assinados = emails.do_registro(s, r.id)[3:]
    assert len(assinados) == 3 and all('assinado por todas as partes' in e.assunto for e in assinados)

    b3.processar_assinados(s)
    registrados = emails.do_registro(s, r.id)[6:]
    assert len(registrados) == 3 and all(r.numero_controle_b3 in e.corpo for e in registrados)


def test_reabrir_janela_pede_assinaturas_de_novo(s, partes):
    from app.services import emails

    r = rascunho(s, partes)
    gerar(s, partes, r)
    envelopes.expirar_vencidos(s, agora=datetime.now(UTC) + timedelta(days=1))
    envelopes.reabrir_janela(s, partes['vendedor'].usuario, r.id)
    reabertos = emails.do_registro(s, r.id)[2:]
    assert len(reabertos) == 2 and all('reabriu a janela' in e.corpo for e in reabertos)


def test_emails_do_registro_tem_tipo(s, partes):
    from app.domain.models import TipoEmail
    from app.services import emails

    r = rascunho(s, partes)
    gerar(s, partes, r)
    for quem in ('vendedor', 'comprador'):
        envelopes.assinar(s, partes[quem].usuario, r.id)
    tipos = [e.tipo for e in emails.do_registro(s, r.id)]
    assert tipos == [TipoEmail.REGISTRO_ASSINATURA] * 2 + [TipoEmail.REGISTRO_ASSINADO] * 2


def test_empresa_assina_com_todos_os_que_assinam_por_ela(s, partes):
    """Assinatura conjunta: a empresa só conta como assinada quando todos os signatários dela assinam."""
    from tests.fabricas import como, membro

    empresa = membro(s, pj=True, assinam=2, operam=1)
    um, dois, analista = (v.usuario for v in empresa.vinculos)
    partes['comprador'] = empresa
    r = rascunho(s, partes)
    gerar(s, partes, r)
    envelope = envelopes.atual(r)
    assert [(a.membro_id, a.usuario_id) for a in envelope.assinaturas if a.membro_id == empresa.id] == [
        (empresa.id, um.id),
        (empresa.id, dois.id),
    ]

    envelopes.assinar(s, partes['vendedor'].usuario, r.id)
    envelopes.assinar(s, como(um, empresa), r.id)
    assert r.estado == Estado.AGUARDANDO_ASSINATURAS
    assert envelopes.situacao_para_o_membro(r, empresa.id, um.id) == 'Aguardando o comprador'
    assert envelopes.situacao_para_o_membro(r, empresa.id, dois.id) == 'Aguardando sua assinatura'
    with pytest.raises(ErroDeNegocio, match='Não há assinatura sua'):
        envelopes.assinar(s, como(analista, empresa), r.id)  # opera, mas não assina
    envelopes.assinar(s, como(dois, empresa), r.id)
    assert r.estado == Estado.ASSINADO


def test_quem_so_opera_cria_o_registro_e_acompanha_por_email(s, partes):
    from app.services import emails
    from tests.fabricas import como, membro

    empresa = membro(s, pj=True, assinam=1, operam=1)
    _, analista = (v.usuario for v in empresa.vinculos)
    partes['vendedor'] = empresa
    empresa.propriedade, empresa.matricula_imovel = 'Fazenda da Empresa', '1.234'
    partes['vendedor'].usuario = como(analista, empresa)  # o rascunho sai pelo analista
    r = rascunho(s, partes)
    assert r.autor_id == analista.id
    gerar(s, partes, r)
    para = {e.para_email: e for e in emails.do_registro(s, r.id)}
    assert analista.email in para and 'Você não assina' in para[analista.email].corpo
    assert envelopes.situacao_para_o_membro(r, empresa.id, analista.id) == 'Aguardando o vendedor e o comprador'


def test_signatario_sem_termos_barra_o_envelope(s, partes):
    from datetime import UTC, datetime

    from app.domain.models import Vinculo
    from tests.fabricas import pessoa

    r = rascunho(s, partes)
    # Depois do rascunho, o comprador ganha mais alguém que assina, ainda sem os termos
    nova = pessoa(s, nome='Sócia Nova')
    partes['comprador'].vinculos.append(Vinculo(usuario=nova, funcao='Sócia', assina=True))
    erros = gerar(s, partes, r)
    assert any('falta Sócia Nova aceitar os termos' in e for e in erros)
    assert r.estado == Estado.RASCUNHO
    partes['comprador'].vinculos[-1].termos_aceitos_em = datetime.now(UTC)
    assert gerar(s, partes, r) == []
