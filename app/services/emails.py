"""E-mail simulado: o MVP grava a mensagem e o link em vez de enviar. A caixa só abre com o login de demonstração."""

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.models import EmailSimulado, TipoEmail
from app.services import auth
from app.services.erros import AcessoNegado

ROTULO_TIPO = {
    TipoEmail.ADESAO_ASSINATURA: 'Adesão · pedido de assinatura',
    TipoEmail.ADESAO_FILA: 'Adesão · na fila do comitê',
    TipoEmail.ADESAO_NAO_SEGUIU: 'Adesão · não seguiu',
    TipoEmail.ADESAO_DILIGENCIA: 'Adesão · diligência do comitê',
    TipoEmail.ADESAO_RECUSADA: 'Adesão · recusada',
    TipoEmail.ADESAO_APROVADA: 'Adesão · aprovada, criar senha',
    TipoEmail.REGISTRO_ASSINATURA: 'Registro · pedido de assinatura',
    TipoEmail.REGISTRO_ASSINADO: 'Registro · assinado por todos',
    TipoEmail.REGISTRO_B3: 'Registro · confirmado na B3',
    TipoEmail.REGISTRO_ENTREGA: 'Registro · entrega',
    TipoEmail.REGISTRO_PAGAMENTO: 'Registro · pagamento',
    TipoEmail.REGISTRO_LIQUIDACAO: 'Registro · liquidação',
    TipoEmail.REGISTRO_PEDIDO: 'Registro · ajuste ou distrato',
    TipoEmail.REGISTRO_OCORRENCIA: 'Registro · ocorrência',
    TipoEmail.CADASTRO_CONVITE: 'Cadastro · criar senha',
    TipoEmail.CADASTRO_VINCULO: 'Cadastro · novo vínculo',
    TipoEmail.CODIGO_ASSINATURA: 'Assinatura · código de confirmação',
    TipoEmail.ACESSO_PEDIDO: 'Acesso · pedido de inclusão ou saída',
    TipoEmail.ACESSO_DECIDIDO: 'Acesso · pedido decidido',
}


def enviar(
    s: Session,
    tipo: TipoEmail,
    *,
    para_nome: str,
    para_email: str,
    assunto: str,
    corpo: str,
    link: str | None = None,
    rotulo_link: str | None = None,
    proposta_id: int | None = None,
    registro_id: int | None = None,
) -> EmailSimulado:
    email = EmailSimulado(
        criado_em=datetime.now(UTC),
        tipo=tipo,
        para_nome=para_nome,
        para_email=para_email,
        assunto=assunto,
        corpo=corpo,
        link=link,
        rotulo_link=rotulo_link,
        proposta_id=proposta_id,
        registro_id=registro_id,
    )
    s.add(email)
    s.flush()
    return email


def caixa(s: Session, limite: int = 200) -> list[EmailSimulado]:
    """Pública, como os botões de login: só existe enquanto o login de demonstração estiver ligado."""
    if not auth.login_demo_ligado():
        raise AcessoNegado('Caixa de e-mails simulada desligada')
    return list(s.scalars(select(EmailSimulado).order_by(EmailSimulado.id.desc()).limit(limite)))


def da_proposta(s: Session, proposta_id: int) -> list[EmailSimulado]:
    return list(
        s.scalars(select(EmailSimulado).where(EmailSimulado.proposta_id == proposta_id).order_by(EmailSimulado.id))
    )


def do_registro(s: Session, registro_id: int) -> list[EmailSimulado]:
    return list(
        s.scalars(select(EmailSimulado).where(EmailSimulado.registro_id == registro_id).order_by(EmailSimulado.id))
    )
