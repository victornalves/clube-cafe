"""Envelope único com janela curta (RN-118 a RN-120) e assinatura simulada, modo embutido.

Na Fase 2, `assinar` passa a ser o retorno do fornecedor (webhook ou consulta); o resto não muda.
"""

from datetime import UTC, date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.estados import VISAO_MEMBRO, Estado, Quem
from app.domain.models import (
    Assinatura,
    DominioB3,
    Envelope,
    Evento,
    Membro,
    PapelNoRegistro,
    Registro,
    SituacaoEnvelope,
    TipoPessoa,
    Usuario,
    ViaRegistro,
)
from app.domain.prevalidacao import prevalidar
from app.services import avisos, documentos, eventos, membros, parametros, registros
from app.services.erros import ErroDeNegocio, NaoEncontrado
from app.services.registros import transicionar


def _agora() -> datetime:
    return datetime.now(UTC)


def atual(registro: Registro) -> Envelope | None:
    return registro.envelopes[-1] if registro.envelopes else None


def minha_pendente(envelope: Envelope | None, membro_id: int, usuario_id: int) -> Assinatura | None:
    """A assinatura que esta pessoa ainda deve, assinando por este membro."""
    if envelope is None:
        return None
    return next((a for a in envelope.pendentes() if a.membro_id == membro_id and a.usuario_id == usuario_id), None)


def situacao_para_o_membro(registro: Registro, membro_id: int, usuario_id: int) -> str:
    """O selo do registro visto por quem opera por uma das partes: diz de quem falta a assinatura."""
    visao = VISAO_MEMBRO[registro.estado]
    if registro.ocorrencia_aberta():
        return 'Em ocorrência'
    envelope = atual(registro)
    if registro.estado != Estado.AGUARDANDO_ASSINATURAS or envelope is None:
        return visao
    if minha_pendente(envelope, membro_id, usuario_id):
        return 'Aguardando sua assinatura'
    # Por parte, não por pessoa: numa empresa com 2 signatários, falta "o comprador" até os dois assinarem
    nomes = list(dict.fromkeys(f'o {a.papel.value}' for a in envelope.pendentes()))
    if not nomes:
        return visao
    lista = f'{", ".join(nomes[:-1])} e {nomes[-1]}' if len(nomes) > 1 else nomes[0]
    return f'Aguardando {lista}'


def _partes(registro: Registro) -> list[tuple[Membro, PapelNoRegistro]]:
    partes = [(registro.vendedor, PapelNoRegistro.VENDEDOR), (registro.comprador, PapelNoRegistro.COMPRADOR)]
    # Cada corretor assina uma vez, mesmo atendendo os dois lados
    partes += [(m, PapelNoRegistro.CORRETOR) for m, _ in registro.corretores]
    return partes


def partes_inaptas(registro: Registro) -> list[str]:
    """Quem não pode assinar agora: membro desativado, sem quem assine, ou com termos pendentes."""
    erros = []
    for m, _ in _partes(registro):
        if not m.ativo:
            erros.append(f'{m.nome} está desativado no Clube.')
        elif not m.signatarios():
            erros.append(f'{m.nome} não tem ninguém cadastrado para assinar.')
        elif pendentes := m.termos_pendentes():
            nomes = ', '.join(v.usuario.nome for v in pendentes)
            erros.append(f'{m.nome}: falta {nomes} aceitar os termos do Clube.')
    return erros


def _abrir(s: Session, registro: Registro, agora: datetime) -> Envelope:
    versao = len(registro.envelopes) + 1
    # Todos os que assinam por cada parte assinam o envelope (assinatura conjunta, decisão de 05/11/2026)
    signatarios = [
        Assinatura(membro_id=m.id, usuario_id=v.usuario_id, papel=papel, nome_assinante=v.usuario.nome)
        for m, papel in _partes(registro)
        for v in m.signatarios()
    ]
    envelope = Envelope(
        versao=versao,
        aberto_em=agora,
        expira_em=agora + timedelta(minutes=parametros.janela_minutos(s)),
        documentos=documentos.gerar(registro, agora.astimezone().date()),
        assinaturas=signatarios,
    )
    registro.envelopes.append(envelope)
    if registro.enviado_as_partes_em is None:
        registro.enviado_as_partes_em = agora
    s.flush()
    return envelope


def _hora(momento: datetime) -> str:
    return momento.astimezone().strftime('%H:%M')


def gerar_envelope(s: Session, usuario: Usuario, registro_id: int) -> list[str]:
    """Pré-valida e, se passar, abre o envelope. Devolve os problemas da pré-validação (vazio se abriu)."""
    registro = registros.rascunho_do_autor(s, usuario, registro_id)
    if pendencias := registros.pendencias_objeto(registro):
        raise ErroDeNegocio(' '.join(pendencias))

    transicionar(s, registro, 'gerar_envelope', Quem.AUTOR, autor=usuario, descricao=f'{usuario.nome} pediu o envelope')
    erros = registros.modalidade_pendente(registro) or partes_inaptas(registro)
    if not erros and registro.com_cpr:
        # Pré-validação da B3 só quando há CPR (15/12/2026): o registro pelo Clube não vai à B3
        dominios = set(s.execute(select(DominioB3.tipo, DominioB3.codigo).where(DominioB3.ativo)).all())
        erros = prevalidar(registro, dominios, date.today())
    if erros:
        transicionar(
            s, registro, 'prevalidacao_falhou', Quem.SISTEMA, autor=None,
            descricao='A pré-validação encontrou problemas e o registro voltou para rascunho', dados={'erros': erros},
        )  # fmt: skip
        return erros

    envelope = _abrir(s, registro, _agora())
    transicionar(
        s, registro, 'prevalidacao_passou', Quem.SISTEMA, autor=None,
        descricao=f'{"Contrato e CPR gerados" if registro.com_cpr else "Contrato gerado"} e enviado para assinatura, '
        f'janela até {_hora(envelope.expira_em)}',
        dados={'envelope': envelope.versao, 'documentos': {d.tipo.value: d.sha256 for d in envelope.documentos}},
    )  # fmt: skip
    avisos.pedir_assinaturas(s, registro, envelope)
    return []


def assinar(s: Session, usuario: Usuario, registro_id: int, evidencias: dict | None = None) -> Registro:
    """`evidencias`: como a pessoa se identificou (código e certificado), vindo de services.assinatura."""
    registro = registros.obter(s, usuario, registro_id)
    envelope = atual(registro)
    if registro.estado != Estado.AGUARDANDO_ASSINATURAS or envelope is None:
        raise ErroDeNegocio('Este envelope não está aberto para assinatura.')
    agora = _agora()
    if envelope.expira_em <= agora:
        raise ErroDeNegocio('A janela de assinatura terminou. Quem criou o registro pode reabrir.')

    eu = membros.do_usuario(s, usuario)
    assinatura = minha_pendente(envelope, eu.id, usuario.id)
    if assinatura is None:
        raise ErroDeNegocio(f'Não há assinatura sua pendente neste envelope, por {eu.nome}.')
    assinatura.assinado_em = agora
    pela = f' pela {eu.nome}' if eu.tipo_pessoa == TipoPessoa.PJ else ''
    documentos_assinados = {d.tipo.value: d.sha256 for d in envelope.documentos if d.tipo in assinatura.documentos}
    eventos.registrar(
        s, autor=usuario, tipo='assinatura', entidade='registro', entidade_id=registro.id,
        descricao=f'{assinatura.nome_assinante} assinou{pela}'
        + (f' com código por {evidencias["canal_rotulo"]} e e-CPF (simulado)' if evidencias else ' (assinatura simulada)'),
        dados={'envelope': envelope.versao, 'papel': assinatura.papel.value, 'documentos': documentos_assinados,
               **({'evidencias': evidencias} if evidencias else {})},
    )  # fmt: skip

    if not envelope.pendentes():
        envelope.situacao = SituacaoEnvelope.CONCLUIDO
        envelope.encerrado_em = agora
        transicionar(
            s, registro, 'concluir_assinaturas', Quem.SISTEMA, autor=None,
            descricao='Contrato assinado por todas as partes',
        )  # fmt: skip
        avisos.envelope_assinado(s, registro, envelope)
        if registro.via == ViaRegistro.CLUBE:
            registrar_no_clube(s, registro, agora)
    return registro


def registrar_no_clube(s: Session, registro: Registro, agora: datetime):
    """Sem CPR, o registro é do Clube: vale assim que a última parte assina, sem B3 (15/12/2026)."""
    registro.registrado_em = agora
    transicionar(
        s, registro, 'registrar_no_clube', Quem.SISTEMA, autor=None,
        descricao=f'Contrato registrado no Clube do Café sob o número {registro.numero}',
    )  # fmt: skip
    avisos.registrado(s, registro, atual(registro))


def _do_autor(s: Session, usuario: Usuario, registro_id: int, estado: Estado) -> Registro:
    registro = registros.obter(s, usuario, registro_id)
    if registro.autor_id != usuario.id:
        raise NaoEncontrado
    if registro.estado != estado:
        raise ErroDeNegocio('Esta ação não está disponível na situação atual do registro.')
    return registro


def cancelar_envelope(s: Session, usuario: Usuario, registro_id: int) -> Registro:
    """O autor cancela enquanto ninguém assinou. Depois disso, vira pedido ao backoffice (RN-71)."""
    registro = _do_autor(s, usuario, registro_id, Estado.AGUARDANDO_ASSINATURAS)
    envelope = atual(registro)
    if any(a.assinado_em for a in envelope.assinaturas):
        raise ErroDeNegocio('Alguém já assinou. Para cancelar agora, fale com o backoffice.')
    envelope.situacao = SituacaoEnvelope.CANCELADO
    envelope.encerrado_em = _agora()
    transicionar(
        s, registro, 'cancelar_envelope', Quem.AUTOR, autor=usuario, descricao=f'{usuario.nome} cancelou o envelope'
    )
    return registro


def reabrir_janela(s: Session, usuario: Usuario, registro_id: int) -> Registro:
    """Nova janela com envelope novo: documentos gerados de novo e todas as assinaturas recomeçam."""
    registro = _do_autor(s, usuario, registro_id, Estado.JANELA_EXPIRADA)
    if erros := partes_inaptas(registro):
        raise ErroDeNegocio(' '.join(erros))
    envelope = _abrir(s, registro, _agora())
    transicionar(
        s, registro, 'reabrir_janela', Quem.AUTOR, autor=usuario,
        descricao=f'{usuario.nome} reabriu a janela de assinatura, até {_hora(envelope.expira_em)}. '
        'Todas as partes assinam de novo',
        dados={'envelope': envelope.versao},
    )  # fmt: skip
    avisos.pedir_assinaturas(s, registro, envelope, reaberto=True)
    return registro


def cancelar_expirado(s: Session, usuario: Usuario, registro_id: int) -> Registro:
    registro = _do_autor(s, usuario, registro_id, Estado.JANELA_EXPIRADA)
    transicionar(
        s, registro, 'cancelar_expirado', Quem.AUTOR, autor=usuario, descricao=f'{usuario.nome} cancelou o registro'
    )
    return registro


def expirar_vencidos(s: Session, agora: datetime | None = None) -> int:
    """Job do sistema: fecha as janelas vencidas (T-09). Reabrir ou cancelar fica com uma pessoa (RN-120)."""
    agora = agora or _agora()
    vencidos = s.scalars(
        select(Envelope)
        .join(Envelope.registro)
        .where(
            Envelope.situacao == SituacaoEnvelope.ABERTO,
            Envelope.expira_em <= agora,
            Registro.estado == Estado.AGUARDANDO_ASSINATURAS,
        )
    ).all()
    for envelope in vencidos:
        envelope.situacao = SituacaoEnvelope.EXPIRADO
        envelope.encerrado_em = agora
        transicionar(
            s, envelope.registro, 'expirar_janela', Quem.SISTEMA, autor=None,
            descricao='A janela de assinatura terminou sem todas as assinaturas',
        )  # fmt: skip
    return len(vencidos)


# Eventos que viram linha do tempo para o membro; o resto fica só na auditoria
TIPOS_LINHA_DO_TEMPO = {
    'registro_criado',
    'prevalidacao_falhou',
    'prevalidacao_passou',
    'assinatura',
    'concluir_assinaturas',
    'expirar_janela',
    'reabrir_janela',
    'cancelar_envelope',
    'cancelar_expirado',
    'confirmar_b3',
    'registrar_no_clube',
    'cancelar_correcao',
    'informar_entrega',
    'pagamento_adiantado',
    'pagamento_recebido',
    'confirmar_pagamento',
    'liquidacao_confirmada',
    'liquidar',
    'baixar_b3',
    'pedido_proposto',
    'pedido_recusado',
    'pedido_cancelado',
    'pedido_aceito',
    'pedido_assinatura',
    'aditivo_assinado',
    'distratar',
    'baixa_distrato',
    'ocorrencia_aberta',
    'ocorrencia_encerrada',
}


def linha_do_tempo(s: Session, usuario: Usuario, registro_id: int) -> list[Evento]:
    registro = registros.obter(s, usuario, registro_id)
    consulta = select(Evento).where(
        Evento.entidade == 'registro', Evento.entidade_id == registro.id, Evento.tipo.in_(TIPOS_LINHA_DO_TEMPO)
    )
    if registro.autor_id != usuario.id and registro.enviado_as_partes_em:
        # O que aconteceu no rascunho, antes do envelope, é só do autor
        consulta = consulta.where(
            (Evento.momento >= registro.enviado_as_partes_em) | (Evento.tipo == 'registro_criado')
        )
    return list(s.scalars(consulta.order_by(Evento.momento, Evento.id)))
