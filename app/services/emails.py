"""E-mail simulado: o MVP grava a mensagem e o link em vez de enviar. A caixa só abre com o login de demonstração."""

import re
from datetime import UTC, datetime
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.models import EmailSimulado, TipoEmail
from app.services import auth
from app.services.erros import AcessoNegado, NaoEncontrado

_jinja = Environment(
    loader=FileSystemLoader(Path(__file__).parent.parent / 'templates'), autoescape=select_autoescape(['html'])
)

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


def _paragrafos(corpo: str) -> list[str]:
    return [p.strip() for p in re.split(r'\n\s*\n|\n', corpo or '') if p.strip()]


def renderizar(
    email: EmailSimulado, base: str, cta_url: str | None = None, simulado: bool = True, base_imagens: str | None = None
) -> str:
    """O e-mail como sairia de verdade: HTML de e-mail (tabelas e estilo inline) com a marca do Clube.

    O código de assinatura vai pelo canal escolhido: no WhatsApp, a mensagem tem o formato de uma conversa.
    `cta_url` troca o destino do botão (a caixa simulada passa pelo login de demonstração); sem ele, é o link real.
    """
    codigo = None
    if email.tipo == TipoEmail.CODIGO_ASSINATURA and (achado := re.search(r'\b(\d{6})\b', email.corpo)):
        codigo = achado.group(1)
    momento = email.criado_em.astimezone()
    contexto = {
        'base': (base if base_imagens is None else base_imagens).rstrip('/'),
        'assunto': email.assunto,
        'titulo': email.assunto,
        'categoria': ROTULO_TIPO.get(email.tipo, 'Clube do Café'),
        'previa': (email.corpo or '')[:140],
        'primeiro_nome': (email.para_nome or '').split()[0] if email.para_nome else 'tudo bem',
        'paragrafos': _paragrafos(email.corpo),
        'codigo': codigo,
        'cta_url': (cta_url or f'{base.rstrip("/")}{email.link}') if email.link else None,
        'cta_rotulo': email.rotulo_link or 'Abrir no Clube do Café',
        'link_visivel': f'{base.rstrip("/")}{email.link}' if email.link else '',
        'simulado': simulado,
        'dia': f'{momento:%d/%m/%Y}',
        'hora': f'{momento:%H:%M}',
        'destino': destino_whatsapp(email),
    }
    modelo = 'whatsapp.html' if email.canal == 'whatsapp' else 'email.html'
    return _jinja.get_template(modelo).render(contexto)


def destino_whatsapp(email: EmailSimulado) -> str:
    """O celular fica no assunto da mensagem de WhatsApp simulada ("WhatsApp para (35) 9…: código …")."""
    achado = re.match(r'WhatsApp para (.+?):', email.assunto or '')
    return achado.group(1) if achado else ''


def obter(s: Session, email_id: int) -> EmailSimulado:
    """Um e-mail da caixa simulada, com as mesmas condições dela."""
    if not auth.login_demo_ligado():
        raise AcessoNegado('Caixa de e-mails simulada desligada')
    email = s.get(EmailSimulado, email_id)
    if email is None:
        raise NaoEncontrado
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
