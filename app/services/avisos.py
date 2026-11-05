"""E-mails do registro para as partes: pedido de assinatura, envelope assinado e registro na B3.

Vão para todas as partes do envelope, inclusive quem criou o registro. O link leva ao detalhe, que pede login.
"""

from datetime import datetime

from sqlalchemy.orm import Session

from app.domain.catalogos import PRODUTOS
from app.domain.formatos import formatar_inteiro, formatar_reais
from app.domain.models import Assinatura, Envelope, PapelNoRegistro, Registro, TipoDocumento, TipoEmail
from app.services import emails

PAPEL = {
    PapelNoRegistro.VENDEDOR: 'vendedor (emitente da CPR)',
    PapelNoRegistro.COMPRADOR: 'comprador (credor da CPR)',
    PapelNoRegistro.CORRETOR: 'corretor (interveniente no contrato)',
}
DOCUMENTO = {TipoDocumento.CONTRATO: 'o contrato', TipoDocumento.CPR: 'a CPR'}


def _hora(momento: datetime) -> str:
    return momento.astimezone().strftime('%d/%m/%Y, às %H:%M')


def _objeto(registro: Registro) -> str:
    produto = PRODUTOS.get(registro.produto or '', 'café')
    valor = f', R$ {formatar_reais(registro.valor_total)}' if registro.valor_total else ''
    return f'{formatar_inteiro(registro.sacas or 0)} sacas de {produto.lower()}{valor}'


def _contrato(registro: Registro) -> str:
    return f'{registro.vendedor.nome} vende a {registro.comprador.nome} {_objeto(registro)}'


def _enviar(s: Session, tipo: TipoEmail, registro: Registro, a: Assinatura, assunto: str, corpo: str, rotulo: str):
    emails.enviar(
        s,
        tipo,
        para_nome=a.nome_assinante,
        para_email=a.membro.usuario.email,
        assunto=assunto,
        corpo=corpo,
        link=f'/registros/{registro.id}',
        rotulo_link=rotulo,
        registro_id=registro.id,
    )


def pedir_assinaturas(s: Session, registro: Registro, envelope: Envelope, *, reaberto: bool = False):
    autor = registro.autor
    for a in envelope.assinaturas:
        quem = 'Você' if a.membro.usuario_id == autor.id else autor.nome
        acao = 'reabriu a janela de assinatura de' if reaberto else 'gerou'
        docs = ' e '.join(DOCUMENTO[t] for t in a.documentos)
        corpo = (
            f'{quem} {acao} o registro {registro.numero}: {_contrato(registro)}. '
            f'Você assina {docs} como {PAPEL[a.papel]}. '
            f'A janela de assinatura fecha em {_hora(envelope.expira_em)}; depois disso, o envelope precisa ser '
            'reaberto e todas as partes assinam de novo.'
        )
        _enviar(
            s,
            TipoEmail.REGISTRO_ASSINATURA,
            registro,
            a,
            f'Assine o registro {registro.numero}',
            corpo,
            'Abrir e assinar',
        )


def envelope_assinado(s: Session, registro: Registro, envelope: Envelope):
    corpo = (
        f'Todas as partes assinaram o registro {registro.numero}: {_contrato(registro)}. '
        'O registro da CPR na B3 está em processamento; você não precisa fazer nada. '
        'Avisamos de novo quando a B3 confirmar.'
    )
    for a in envelope.assinaturas:
        _enviar(
            s,
            TipoEmail.REGISTRO_ASSINADO,
            registro,
            a,
            f'Registro {registro.numero} assinado por todas as partes',
            corpo,
            'Ver o registro',
        )


def registrado(s: Session, registro: Registro, envelope: Envelope):
    corpo = (
        f'A B3 confirmou o registro {registro.numero} ({_contrato(registro)}) sob o número de controle '
        f'{registro.numero_controle_b3}. O contrato e a CPR assinados ficam disponíveis no registro.'
    )
    for a in envelope.assinaturas:
        _enviar(
            s,
            TipoEmail.REGISTRO_B3,
            registro,
            a,
            f'Registro {registro.numero} confirmado na B3',
            corpo,
            'Ver o registro',
        )
