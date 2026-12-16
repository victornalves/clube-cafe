"""Assinatura do contrato em passos, como num serviço de assinatura eletrônica (F, decisão de 15/12/2026).

1. A pessoa revisa o resumo (os documentos ficam a um clique, sem precisar ler tudo antes).
2. Pede um código de 6 dígitos por e-mail ou WhatsApp. O MVP não envia nada: a mensagem fica nas notificações.
3. Confirma o código (até 5 tentativas, vale 10 minutos).
4. Assina com o e-CPF dela, sempre: o certificado tem de ser da própria pessoa e estar válido. Simulado.

O que identificou a pessoa (canal, quando confirmou o código, certificado) vai para o log, com o hash dos documentos.
"""

import hashlib
import secrets
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.estados import Estado
from app.domain.formatos import so_digitos
from app.domain.models import CodigoAssinatura, Registro, TipoEmail, Usuario
from app.services import emails, envelopes, membros, registros
from app.services.erros import ErroDeNegocio

VALIDADE_CODIGO = timedelta(minutes=10)
TENTATIVAS = 5
CANAIS = {'email': 'e-mail', 'whatsapp': 'WhatsApp'}
TIPOS_CERTIFICADO = {'A1': 'Arquivo A1', 'A3': 'Token ou cartão A3', 'nuvem': 'Certificado em nuvem'}


@dataclass
class Certificado:
    titular: str
    cpf: str
    emissor: str
    tipo: str
    validade: date

    @property
    def valido(self) -> bool:
        return self.validade >= date.today()


def _agora() -> datetime:
    return datetime.now(UTC)


def _hash(codigo: str, codigo_id_sal: str) -> str:
    return hashlib.sha256(f'{codigo_id_sal}:{codigo}'.encode()).hexdigest()


def mascarar_email(email: str) -> str:
    nome, _, dominio = email.partition('@')
    return f'{nome[:2]}{"•" * max(1, len(nome) - 2)}@{dominio}'


def mascarar_celular(celular: str | None) -> str | None:
    digitos = so_digitos(celular or '')
    if len(digitos) < 10:
        return None
    return f'({digitos[:2]}) •••••-{digitos[-4:]}'


def certificado(usuario: Usuario) -> Certificado | None:
    if not usuario.certificado_emissor or not usuario.certificado_validade:
        return None
    return Certificado(usuario.nome, usuario.cpf or '', usuario.certificado_emissor, usuario.certificado_tipo or 'A3',
                       usuario.certificado_validade)  # fmt: skip


def _minha_assinatura(s: Session, usuario: Usuario, registro_id: int):
    registro = registros.obter(s, usuario, registro_id)
    envelope = envelopes.atual(registro)
    if registro.estado != Estado.AGUARDANDO_ASSINATURAS or envelope is None:
        raise ErroDeNegocio('Este envelope não está aberto para assinatura.')
    if envelope.expira_em <= _agora():
        raise ErroDeNegocio('A janela de assinatura terminou. Quem criou o registro pode reabrir.')
    eu = membros.do_usuario(s, usuario)
    assinatura = envelopes.minha_pendente(envelope, eu.id, usuario.id)
    if assinatura is None:
        raise ErroDeNegocio(f'Não há assinatura sua pendente neste envelope, por {eu.nome}.')
    return registro, envelope, assinatura


def codigo_atual(s: Session, usuario: Usuario, envelope_id: int) -> CodigoAssinatura | None:
    return s.scalar(
        select(CodigoAssinatura)
        .where(CodigoAssinatura.usuario_id == usuario.id, CodigoAssinatura.envelope_id == envelope_id)
        .order_by(CodigoAssinatura.id.desc())
        .limit(1)
    )


def pedir_codigo(s: Session, usuario: Usuario, registro_id: int, canal: str) -> str:
    """Gera o código e deixa a mensagem simulada. Devolve o código só para a demonstração mostrar na tela."""
    registro, envelope, _ = _minha_assinatura(s, usuario, registro_id)
    if canal not in CANAIS:
        raise ErroDeNegocio('Escolha e-mail ou WhatsApp.')
    destino = usuario.email
    if canal == 'whatsapp':
        destino = mascarar_celular(usuario.celular)
        if destino is None:
            raise ErroDeNegocio('Cadastre um celular em Minha conta para receber o código por WhatsApp.')
    anterior = codigo_atual(s, usuario, envelope.id)
    if anterior and anterior.confirmado_em is None and (_agora() - anterior.criado_em) < timedelta(seconds=30):
        raise ErroDeNegocio('Acabamos de enviar um código. Espere 30 segundos para pedir outro.')
    codigo = f'{secrets.randbelow(10**6):06d}'
    sal = secrets.token_hex(8)
    s.add(CodigoAssinatura(usuario_id=usuario.id, envelope_id=envelope.id, canal=canal,
                           codigo_hash=f'{sal}${_hash(codigo, sal)}', criado_em=_agora(),
                           expira_em=_agora() + VALIDADE_CODIGO))  # fmt: skip
    corpo = (
        f'Seu código para assinar o registro {registro.numero} no Clube do Café é {codigo}. Vale por 10 minutos. '
        'Não compartilhe: ninguém do Clube pede este código.'
    )
    mensagem = emails.enviar(
        s, TipoEmail.CODIGO_ASSINATURA, para_nome=usuario.nome, para_email=usuario.email,
        assunto=f'Código de assinatura: {codigo}' if canal == 'email' else f'WhatsApp para {destino}: código {codigo}',
        corpo=corpo, link=f'/registros/{registro.id}/assinar', rotulo_link='Voltar para a assinatura',
        registro_id=registro.id,
    )  # fmt: skip
    mensagem.canal = canal
    s.flush()
    return codigo


def confirmar_codigo(s: Session, usuario: Usuario, registro_id: int, codigo: str) -> CodigoAssinatura:
    _, envelope, _ = _minha_assinatura(s, usuario, registro_id)
    pedido = codigo_atual(s, usuario, envelope.id)
    if pedido is None:
        raise ErroDeNegocio('Peça o código primeiro.')
    if pedido.confirmado_em:
        return pedido
    if pedido.expira_em <= _agora():
        raise ErroDeNegocio('O código venceu. Peça outro.')
    if pedido.tentativas >= TENTATIVAS:
        raise ErroDeNegocio('Tentativas esgotadas. Peça outro código.')
    pedido.tentativas += 1
    sal, _, esperado = pedido.codigo_hash.partition('$')
    if not secrets.compare_digest(_hash(so_digitos(codigo or ''), sal), esperado):
        restam = TENTATIVAS - pedido.tentativas
        s.flush()
        raise ErroDeNegocio(
            f'Código não confere. {"Restam " + str(restam) + " tentativas." if restam else "Peça outro."}'
        )
    pedido.confirmado_em = _agora()
    return pedido


def assinar(s: Session, usuario: Usuario, registro_id: int) -> Registro:
    """O último passo: com o código confirmado neste envelope e o e-CPF válido da própria pessoa."""
    _, envelope, _ = _minha_assinatura(s, usuario, registro_id)
    pedido = codigo_atual(s, usuario, envelope.id)
    if pedido is None or pedido.confirmado_em is None:
        raise ErroDeNegocio('Confirme o código antes de assinar.')
    if _agora() - pedido.confirmado_em > VALIDADE_CODIGO:
        raise ErroDeNegocio('A confirmação do código venceu. Peça outro código.')
    cert = certificado(usuario)
    if cert is None:
        raise ErroDeNegocio('Você ainda não tem um e-CPF cadastrado. Cadastre em Minha conta para assinar.')
    if not cert.valido:
        raise ErroDeNegocio(f'Seu e-CPF venceu em {cert.validade:%d/%m/%Y}. Renove e cadastre o novo em Minha conta.')
    evidencias = {
        'canal': pedido.canal, 'canal_rotulo': CANAIS[pedido.canal],
        'codigo_confirmado_em': pedido.confirmado_em.isoformat(),
        'certificado': {'emissor': cert.emissor, 'tipo': cert.tipo, 'validade': cert.validade.isoformat(),
                        'cpf_titular': cert.cpf},
    }  # fmt: skip
    return envelopes.assinar(s, usuario, registro_id, evidencias)


def cadastrar_certificado(s: Session, usuario: Usuario, emissor: str, tipo: str, validade: date):
    """Simulado: na versão final, a pessoa conecta o certificado e o sistema lê emissor, CPF e validade dele."""
    if not (emissor or '').strip():
        raise ErroDeNegocio('Informe a autoridade certificadora.')
    if tipo not in TIPOS_CERTIFICADO:
        raise ErroDeNegocio('Escolha o tipo do certificado.')
    if validade < date.today():
        raise ErroDeNegocio('Este certificado já venceu.')
    u = s.get(Usuario, usuario.id)
    u.certificado_emissor, u.certificado_tipo, u.certificado_validade = emissor.strip(), tipo, validade
    from app.services import eventos

    eventos.registrar(s, autor=u, tipo='certificado_cadastrado', entidade='usuario', entidade_id=u.id,
                      descricao=f'{u.nome} cadastrou o e-CPF ({emissor.strip()}, {tipo}, válido até '
                      f'{validade:%d/%m/%Y}) (simulado)')  # fmt: skip


def cadastrar_celular(s: Session, usuario: Usuario, celular: str):
    digitos = so_digitos(celular or '')
    if len(digitos) not in (10, 11):
        raise ErroDeNegocio('Informe o celular com DDD.')
    s.get(Usuario, usuario.id).celular = digitos
