"""O que a pessoa precisa fazer agora, e um resumo da operação dela. Alimenta a tela Início do membro e o contador
do menu (decisão de 15/12/2026). Só dados do próprio membro: o Clube não mostra números gerais a quem é membro.
"""

from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.domain.catalogos import MESES
from app.domain.estados import Estado
from app.domain.models import EmailSimulado, Membro, Registro, Usuario, Vinculo
from app.services import envelopes, liquidacao, membros, pedidos, registros

EM_VIGOR = (Estado.REGISTRADO, Estado.ENTREGUE, Estado.PAGO)
EM_ASSINATURA = (Estado.AGUARDANDO_ASSINATURAS, Estado.JANELA_EXPIRADA, Estado.PRE_VALIDANDO)


@dataclass
class Pendencia:
    titulo: str
    detalhe: str
    link: str
    icone: str
    urgente: bool = False
    expira_em: datetime | None = None  # janela de assinatura: a tela mostra o cronômetro


@dataclass
class Resumo:
    em_vigor: int = 0
    em_assinatura: int = 0
    rascunhos: int = 0
    sacas_em_aberto: int = 0
    valor_em_aberto: Decimal = Decimal(0)
    liquidados_no_ano: int = 0
    pela_b3: int = 0
    pelo_clube: int = 0
    proximas_entregas: list[tuple[str, int, int]] = field(default_factory=list)  # (mês/ano, sacas, contratos)


def _contraparte(registro: Registro, eu: Membro) -> str:
    if eu.id == registro.vendedor_id:
        return registro.comprador.nome
    if eu.id == registro.comprador_id:
        return registro.vendedor.nome
    return f'{registro.vendedor.nome} e {registro.comprador.nome}'


def pendencias(s: Session, usuario: Usuario, lista: list[Registro] | None = None) -> list[Pendencia]:
    """As ações que esperam esta pessoa, pelo membro em nome de quem ela opera, das mais urgentes às outras."""
    eu = membros.do_usuario(s, usuario)
    vinculo = membros.vinculo_ativo(s, usuario)
    lista = registros.listar(s, usuario) if lista is None else lista
    itens: list[Pendencia] = []
    hoje = date.today()
    for r in lista:
        link = f'/registros/{r.id}'
        com = _contraparte(r, eu)
        envelope = envelopes.atual(r)
        if r.estado == Estado.AGUARDANDO_ASSINATURAS and envelopes.minha_pendente(envelope, eu.id, usuario.id):
            itens.append(Pendencia(f'Assinar {r.numero}', f'Contrato com {com}. A janela de assinatura está aberta.',
                                   f'{link}/assinar', 'draw', urgente=True, expira_em=envelope.expira_em))  # fmt: skip
        elif r.estado == Estado.JANELA_EXPIRADA and r.autor_id == usuario.id:
            itens.append(Pendencia(f'Reabrir ou cancelar {r.numero}', f'A janela de assinatura com {com} terminou '
                                   'sem todas as assinaturas.', link, 'timer_off', urgente=True))  # fmt: skip
        if r.ocorrencia_aberta():
            continue
        p = r.pedido_aberto()
        if p and p.situacao == 'aguardando_resposta' and p.proposto_por_membro_id != eu.id and vinculo.assina:
            itens.append(Pendencia(f'Responder ao pedido {p.numero}', f'{p.proposto_por.nome}: {pedidos.resumo(p, r)}',
                                   link, 'mark_email_unread'))  # fmt: skip
        elif p and p.situacao == 'em_assinatura' and pedidos.minha_assinatura(p, eu.id, usuario.id):
            itens.append(Pendencia(f'Assinar o pedido {p.numero}', f'{pedidos.resumo(p, r)}', link, 'draw',
                                   urgente=True))  # fmt: skip
        if eu.id == r.vendedor_id and r.estado == Estado.REGISTRADO and not liquidacao.quando_pode_entregar(r, hoje):
            itens.append(Pendencia(f'Informar a entrega de {r.numero}', f'{r.sacas} sacas no {r.armazem}, para {com}.',
                                   link, 'local_shipping'))  # fmt: skip
        elif eu.id == r.vendedor_id and r.estado == Estado.ENTREGUE:
            itens.append(Pendencia(f'Confirmar o pagamento de {r.numero}', f'Quando {com} pagar, confirme aqui.',
                                   link, 'payments'))  # fmt: skip
        elif r.estado == Estado.PAGO and eu in liquidacao.faltam_confirmar(r) and vinculo.assina:
            itens.append(Pendencia(f'Confirmar a liquidação de {r.numero}', f'Contrato com {com} entregue e pago.',
                                   link, 'task_alt'))  # fmt: skip
    return sorted(itens, key=lambda p: (not p.urgente, p.expira_em or datetime.max.replace(tzinfo=UTC)))


def resumo(s: Session, usuario: Usuario, lista: list[Registro] | None = None) -> Resumo:
    lista = registros.listar(s, usuario) if lista is None else lista
    hoje = date.today()
    r = Resumo()
    entregas: dict[tuple[int, int], list[int]] = {}
    for reg in lista:
        if reg.estado == Estado.RASCUNHO and reg.autor_id == usuario.id:
            r.rascunhos += 1
        elif reg.estado in EM_ASSINATURA:
            r.em_assinatura += 1
        elif reg.estado in EM_VIGOR:
            r.em_vigor += 1
            r.sacas_em_aberto += reg.sacas or 0
            r.valor_em_aberto += reg.valor_total or 0
            if reg.com_cpr:
                r.pela_b3 += 1
            else:
                r.pelo_clube += 1
            if reg.estado == Estado.REGISTRADO:
                chave = (reg.entrega_ano, reg.entrega_mes)
                entregas.setdefault(chave, [0, 0])
                entregas[chave][0] += reg.sacas or 0
                entregas[chave][1] += 1
        elif reg.estado in (Estado.LIQUIDADO, Estado.BAIXADO) and reg.atualizado_em.year == hoje.year:
            r.liquidados_no_ano += 1
    r.proximas_entregas = [
        (f'{MESES[mes - 1][:3]}/{ano}', sacas, n) for (ano, mes), (sacas, n) in sorted(entregas.items())[:6]
    ]
    return r


def contador(s: Session, usuario: Usuario) -> int:
    """Quantas ações esperam a pessoa: o número no menu e na navegação do celular."""
    try:
        return len(pendencias(s, usuario))
    except Exception:  # noqa: BLE001 — o contador nunca derruba a página
        return 0


def avisos_nao_lidos(s: Session, usuario: Usuario) -> int:
    return (
        s.scalar(
            select(func.count(EmailSimulado.id)).where(
                EmailSimulado.para_email == usuario.email, EmailSimulado.lido_em.is_(None)
            )
        )
        or 0
    )


def empresas(s: Session, usuario: Usuario) -> list[Vinculo]:
    return membros.vinculos_do_usuario(s, usuario)
