"""Avisos do Clube aos membros e notificações da pessoa (decisão de 15/12/2026).

Avisos: o backoffice publica e retira; cada membro marca como lido. Notificações: os e-mails (simulados) que a pessoa
recebeu, lidos também dentro do app. O WhatsApp aparece como canal, mas o MVP não envia nada.
"""

from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import select, update
from sqlalchemy.orm import Session, selectinload

from app.domain.models import AvisoClube, EmailSimulado, LeituraAviso, Papel, Usuario
from app.services import eventos
from app.services.erros import ErroDeNegocio, exigir_papel


@dataclass
class AvisoLido:
    aviso: AvisoClube
    lido: bool


def avisos_ativos(s: Session, usuario: Usuario, limite: int | None = None) -> list[AvisoLido]:
    consulta = (
        select(AvisoClube).where(AvisoClube.retirado_em.is_(None))
        .order_by(AvisoClube.importante.desc(), AvisoClube.publicado_em.desc())
    )  # fmt: skip
    if limite:
        consulta = consulta.limit(limite)
    avisos = list(s.scalars(consulta))
    lidos = set(
        s.scalars(
            select(LeituraAviso.aviso_id).where(
                LeituraAviso.usuario_id == usuario.id, LeituraAviso.aviso_id.in_([a.id for a in avisos])
            )
        )
    )
    return [AvisoLido(a, a.id in lidos) for a in avisos]


def marcar_aviso_lido(s: Session, usuario: Usuario, aviso_id: int):
    ja = s.scalar(select(LeituraAviso).where(LeituraAviso.aviso_id == aviso_id, LeituraAviso.usuario_id == usuario.id))
    if ja is None:
        s.add(LeituraAviso(aviso_id=aviso_id, usuario_id=usuario.id, lido_em=datetime.now(UTC)))
        s.flush()


def listar_avisos(s: Session, operador: Usuario) -> list[AvisoClube]:
    exigir_papel(operador, Papel.OPERADOR)
    return list(
        s.scalars(
            select(AvisoClube).options(selectinload(AvisoClube.publicado_por)).order_by(AvisoClube.publicado_em.desc())
        )
    )


def leituras(s: Session, aviso_id: int) -> int:
    return len(s.scalars(select(LeituraAviso.id).where(LeituraAviso.aviso_id == aviso_id)).all())


def publicar(s: Session, operador: Usuario, titulo: str, texto: str, importante: bool = False) -> AvisoClube:
    exigir_papel(operador, Papel.OPERADOR)
    titulo, texto = (titulo or '').strip(), (texto or '').strip()
    if not titulo or not texto:
        raise ErroDeNegocio('O aviso precisa de título e texto.')
    if len(titulo) > 150 or len(texto) > 3000:
        raise ErroDeNegocio('Título até 150 caracteres, texto até 3.000.')
    aviso = AvisoClube(titulo=titulo, texto=texto, importante=importante, publicado_em=datetime.now(UTC),
                       publicado_por_id=operador.id)  # fmt: skip
    s.add(aviso)
    s.flush()
    eventos.registrar(s, autor=operador, tipo='aviso_publicado', entidade='aviso_clube', entidade_id=aviso.id,
                      descricao=f'Aviso aos membros publicado: {titulo}' + (' (importante)' if importante else ''))  # fmt: skip
    return aviso


def retirar(s: Session, operador: Usuario, aviso_id: int):
    exigir_papel(operador, Papel.OPERADOR)
    aviso = s.get(AvisoClube, aviso_id)
    if aviso is None or aviso.retirado_em:
        raise ErroDeNegocio('Aviso não encontrado ou já retirado.')
    aviso.retirado_em = datetime.now(UTC)
    eventos.registrar(s, autor=operador, tipo='aviso_retirado', entidade='aviso_clube', entidade_id=aviso.id,
                      descricao=f'Aviso aos membros retirado: {aviso.titulo}')  # fmt: skip


def notificacoes(s: Session, usuario: Usuario, limite: int | None = None) -> list[EmailSimulado]:
    consulta = (
        select(EmailSimulado).where(EmailSimulado.para_email == usuario.email)
        .order_by(EmailSimulado.criado_em.desc(), EmailSimulado.id.desc())
    )  # fmt: skip
    if limite:
        consulta = consulta.limit(limite)
    return list(s.scalars(consulta))


def notificacao(s: Session, usuario: Usuario, email_id: int) -> EmailSimulado:
    email = s.get(EmailSimulado, email_id)
    if email is None or email.para_email != usuario.email:
        raise ErroDeNegocio('Notificação não encontrada.')
    return email


def marcar_lida(s: Session, usuario: Usuario, email_id: int) -> EmailSimulado:
    email = notificacao(s, usuario, email_id)
    if email.lido_em is None:
        email.lido_em = datetime.now(UTC)
    return email


def marcar_todas_lidas(s: Session, usuario: Usuario) -> int:
    resultado = s.execute(
        update(EmailSimulado)
        .where(EmailSimulado.para_email == usuario.email, EmailSimulado.lido_em.is_(None))
        .values(lido_em=datetime.now(UTC))
    )
    return resultado.rowcount
