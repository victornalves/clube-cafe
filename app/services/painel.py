"""Painel do backoffice (decisão de 15/12/2026): o que pede ação hoje e os números da operação do Clube."""

from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.domain.adesao import SituacaoProposta
from app.domain.catalogos import MESES
from app.domain.estados import Estado
from app.domain.formatos import prazo_legal
from app.domain.models import (
    Envelope,
    Membro,
    Ocorrencia,
    Papel,
    PedidoAcesso,
    PropostaAdesao,
    Registro,
    SituacaoEnvelope,
    Usuario,
    ViaRegistro,
)
from app.services import b3
from app.services.erros import exigir_papel

VIGENTES = (Estado.REGISTRADO, Estado.ENTREGUE, Estado.PAGO)
FECHADOS = (Estado.LIQUIDADO, Estado.BAIXADO, Estado.DISTRATADO)
ASSINADOS = (*VIGENTES, *FECHADOS, Estado.ASSINADO, Estado.ENVIANDO_B3, Estado.FALHA_B3, Estado.EM_CORRECAO)


def contar_pendencias(s: Session, usuario: Usuario) -> int:
    return (
        s.scalar(select(func.count(Registro.id)).where(Registro.estado.in_([Estado.FALHA_B3, Estado.EM_CORRECAO]))) or 0
    )


def contar_propostas(s: Session, usuario: Usuario) -> int:
    return (
        s.scalar(
            select(func.count(PropostaAdesao.id)).where(
                PropostaAdesao.situacao == SituacaoProposta.EM_FILA_COMITE.value
            )
        )
        or 0
    )


def contar_acessos(s: Session, usuario: Usuario) -> int:
    return s.scalar(select(func.count(PedidoAcesso.id)).where(PedidoAcesso.situacao == 'aguardando')) or 0


@dataclass
class ItemAcao:
    titulo: str
    detalhe: str
    link: str
    icone: str
    tom: str = 'neutro'  # neutro | atencao | erro
    expira_em: datetime | None = None


@dataclass
class Painel:
    acoes: list[ItemAcao] = field(default_factory=list)
    envelopes_abertos: list[tuple[Registro, Envelope]] = field(default_factory=list)
    por_situacao: dict[str, int] = field(default_factory=dict)
    contratos_mes: int = 0
    sacas_mes: int = 0
    valor_mes: Decimal = Decimal(0)
    contratos_ano: int = 0
    sacas_ano: int = 0
    valor_ano: Decimal = Decimal(0)
    vigentes: int = 0
    sacas_vigentes: int = 0
    pela_b3: int = 0
    pelo_clube: int = 0
    por_mes: list[tuple[str, int, int]] = field(default_factory=list)  # (rótulo, B3, Clube) nos últimos 12 meses
    membros_ativos: int = 0
    vendedores: int = 0
    emitem_cpr: int = 0
    pessoas: int = 0
    funil: list[tuple[str, int]] = field(default_factory=list)
    assinatura_minutos: float | None = None
    janelas_expiradas_pct: float | None = None


def _mes(d: datetime) -> tuple[int, int]:
    d = d.astimezone()
    return d.year, d.month


def montar(s: Session, operador: Usuario, hoje: date | None = None) -> Painel:
    exigir_papel(operador, Papel.OPERADOR)
    hoje = hoje or date.today()
    p = Painel()

    # Para agir hoje
    for pend in b3.pendencias(s, operador):
        r, dias = pend.registro, pend.prazo.dias_uteis_restantes
        prazo = prazo_legal(dias)
        p.acoes.append(ItemAcao(
            f'{r.numero}: {"falha na B3" if r.estado == Estado.FALHA_B3 else "em correção"}',
            prazo + (f' · com {r.responsavel.nome}' if r.responsavel else ' · ninguém assumiu'),
            f'/backoffice/registros/{r.id}', 'error' if dias <= 5 else 'pending_actions', 'erro' if dias <= 5 else 'atencao',
        ))  # fmt: skip
    fila = contar_propostas(s, operador)
    if fila:
        p.acoes.append(ItemAcao(f'{fila} proposta{"s" if fila > 1 else ""} na fila do comitê',
                                'Prontas para o relatório da próxima reunião', '/backoffice/propostas', 'how_to_reg'))  # fmt: skip
    acessos = contar_acessos(s, operador)
    if acessos:
        p.acoes.append(ItemAcao(f'{acessos} pedido{"s" if acessos > 1 else ""} de acesso',
                                'Administradores pedindo inclusão ou saída de pessoas', '/backoffice/acessos',
                                'manage_accounts', 'atencao'))  # fmt: skip
    for o in s.scalars(select(Ocorrencia).options(joinedload(Ocorrencia.registro), joinedload(Ocorrencia.aberta_por))
                       .where(Ocorrencia.encerrada_em.is_(None))):  # fmt: skip
        p.acoes.append(ItemAcao(f'Ocorrência no {o.registro.numero}', f'Aberta por {o.aberta_por.nome}',
                                f'/backoffice/registros/{o.registro_id}', 'report', 'erro'))  # fmt: skip
    expirados = s.scalars(select(Registro).where(Registro.estado == Estado.JANELA_EXPIRADA)).all()
    if expirados:
        p.acoes.append(ItemAcao(f'{len(expirados)} janela{"s" if len(expirados) > 1 else ""} de assinatura expirada'
                                f'{"s" if len(expirados) > 1 else ""}', 'O autor reabre ou cancela; acompanhe se demorar',
                                '/backoffice/registros?situacao=janela_expirada', 'timer_off'))  # fmt: skip
    atrasadas = [
        r for r in s.scalars(select(Registro).where(Registro.estado == Estado.REGISTRADO))
        if r.entrega_ano and (r.entrega_ano, r.entrega_mes) < (hoje.year, hoje.month)
    ]  # fmt: skip
    if atrasadas:
        p.acoes.append(ItemAcao(f'{len(atrasadas)} entrega{"s" if len(atrasadas) > 1 else ""} atrasada'
                                f'{"s" if len(atrasadas) > 1 else ""}', 'O mês de entrega passou sem a entrega informada',
                                '/backoffice/registros?situacao=registrado', 'local_shipping', 'atencao'))  # fmt: skip

    agora = datetime.now(UTC)
    p.envelopes_abertos = list(s.execute(
        select(Registro, Envelope).join(Envelope, Envelope.registro_id == Registro.id)
        .where(Envelope.situacao == SituacaoEnvelope.ABERTO, Envelope.expira_em > agora)
        .order_by(Envelope.expira_em)
    ).all())  # fmt: skip

    # Números da operação
    todos = list(s.scalars(select(Registro)))
    for r in todos:
        chave = r.estado.value
        p.por_situacao[chave] = p.por_situacao.get(chave, 0) + 1
        if r.estado in VIGENTES:
            p.vigentes += 1
            p.sacas_vigentes += r.sacas or 0
        if r.registrado_em is None:
            continue
        if r.via == ViaRegistro.B3:
            p.pela_b3 += 1
        else:
            p.pelo_clube += 1
        ano, mes = _mes(r.registrado_em)
        if ano == hoje.year:
            p.contratos_ano += 1
            p.sacas_ano += r.sacas or 0
            p.valor_ano += r.valor_total or 0
            if mes == hoje.month:
                p.contratos_mes += 1
                p.sacas_mes += r.sacas or 0
                p.valor_mes += r.valor_total or 0
    meses, a, m = [], hoje.year, hoje.month
    for _ in range(12):
        meses.insert(0, (a, m))
        a, m = (a, m - 1) if m > 1 else (a - 1, 12)
    contagem = {m: [0, 0] for m in meses}
    for r in todos:
        if r.registrado_em and (m := _mes(r.registrado_em)) in contagem:
            contagem[m][0 if r.via == ViaRegistro.B3 else 1] += 1
    p.por_mes = [(f'{MESES[m - 1][:3]}/{str(a)[2:]}', *contagem[(a, m)]) for a, m in meses]

    membros = list(s.scalars(select(Membro).where(Membro.ativo)))
    p.membros_ativos = len(membros)
    p.vendedores = sum(m.pode_vender for m in membros)
    p.emitem_cpr = sum(m.emite_cpr for m in membros)
    p.pessoas = s.scalar(select(func.count(Usuario.id)).where(Usuario.papel == Papel.MEMBRO, Usuario.ativo)) or 0

    situacoes = dict(s.execute(select(PropostaAdesao.situacao, func.count()).group_by(PropostaAdesao.situacao)).all())
    p.funil = [
        ('Aguardando assinaturas', situacoes.get(SituacaoProposta.AGUARDANDO_ASSINATURAS.value, 0)),
        ('Na fila do comitê', situacoes.get(SituacaoProposta.EM_FILA_COMITE.value, 0)),
        ('Em diligência', situacoes.get(SituacaoProposta.EM_DILIGENCIA.value, 0)),
        ('Aprovadas', situacoes.get(SituacaoProposta.APROVADA.value, 0)),
        ('Recusadas', situacoes.get(SituacaoProposta.RECUSADA.value, 0)),
        ('Não seguiram', situacoes.get(SituacaoProposta.ASSINATURA_RECUSADA.value, 0)
         + situacoes.get(SituacaoProposta.EXPIRADA.value, 0)),
    ]  # fmt: skip

    envelopes = list(s.scalars(select(Envelope).where(Envelope.registro_id.is_not(None))))
    concluidos = [e for e in envelopes if e.situacao == SituacaoEnvelope.CONCLUIDO and e.encerrado_em]
    if concluidos:
        p.assinatura_minutos = (
            sum((e.encerrado_em - e.aberto_em).total_seconds() for e in concluidos) / 60 / len(concluidos)
        )
    encerrados = [e for e in envelopes if e.situacao in (SituacaoEnvelope.CONCLUIDO, SituacaoEnvelope.EXPIRADO)]
    if encerrados:
        p.janelas_expiradas_pct = (
            100 * sum(e.situacao == SituacaoEnvelope.EXPIRADO for e in encerrados) / len(encerrados)
        )
    return p
