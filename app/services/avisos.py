"""E-mails do registro: pedido de assinatura, envelope assinado e registro na B3.

Vão para cada pessoa que assina (numa empresa, todas as que assinam por ela) e para quem criou o registro, mesmo
que só opere. O link leva ao detalhe, que pede login.
"""

from datetime import datetime

from sqlalchemy.orm import Session

from app.domain.catalogos import PRODUTOS
from app.domain.formatos import formatar_inteiro, formatar_reais
from app.domain.models import (
    Assinatura,
    Envelope,
    PapelNoRegistro,
    Registro,
    TipoDocumento,
    TipoEmail,
    TipoPessoa,
    Usuario,
)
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


def _enviar(s: Session, tipo: TipoEmail, registro: Registro, para: Usuario, assunto: str, corpo: str, rotulo: str):
    emails.enviar(
        s,
        tipo,
        para_nome=para.nome,
        para_email=para.email,
        assunto=assunto,
        corpo=corpo,
        link=f'/registros/{registro.id}',
        rotulo_link=rotulo,
        registro_id=registro.id,
    )


def _pela(a: Assinatura) -> str:
    return f' pela {a.membro.nome}' if a.membro.tipo_pessoa == TipoPessoa.PJ else ''


def _todos(registro: Registro, envelope: Envelope) -> list[Usuario]:
    """Quem assina, mais quem criou o registro (que pode só operar, sem assinar). Cada pessoa uma vez."""
    pessoas = {a.usuario_id: a.usuario for a in envelope.assinaturas}
    pessoas.setdefault(registro.autor_id, registro.autor)
    return list(pessoas.values())


def pedir_assinaturas(s: Session, registro: Registro, envelope: Envelope, *, reaberto: bool = False):
    autor = registro.autor
    acao = 'reabriu a janela de assinatura de' if reaberto else 'gerou'
    prazo = (
        f'A janela de assinatura fecha em {_hora(envelope.expira_em)}; depois disso, o envelope precisa ser '
        'reaberto e todas as partes assinam de novo.'
    )
    for a in envelope.assinaturas:
        quem = 'Você' if a.usuario_id == autor.id else autor.nome
        docs = ' e '.join(DOCUMENTO[t] for t in a.documentos)
        corpo = (
            f'{quem} {acao} o registro {registro.numero}: {_contrato(registro)}. '
            f'Você assina {docs}{_pela(a)} como {PAPEL[a.papel]}. {prazo}'
        )
        _enviar(s, TipoEmail.REGISTRO_ASSINATURA, registro, a.usuario, f'Assine o registro {registro.numero}', corpo,
                'Abrir e assinar')  # fmt: skip
    if all(a.usuario_id != autor.id for a in envelope.assinaturas):
        corpo = (
            f'Você {acao} o registro {registro.numero}: {_contrato(registro)}. Você não assina; '
            f'as partes foram avisadas por e-mail. {prazo}'
        )
        _enviar(s, TipoEmail.REGISTRO_ASSINATURA, registro, autor, f'Registro {registro.numero} enviado para assinatura',
                corpo, 'Acompanhar o registro')  # fmt: skip


def envelope_assinado(s: Session, registro: Registro, envelope: Envelope):
    corpo = (
        f'Todas as partes assinaram o registro {registro.numero}: {_contrato(registro)}. '
        'O registro da CPR na B3 está em processamento; você não precisa fazer nada. '
        'Avisamos de novo quando a B3 confirmar.'
    )
    for pessoa in _todos(registro, envelope):
        _enviar(s, TipoEmail.REGISTRO_ASSINADO, registro, pessoa,
                f'Registro {registro.numero} assinado por todas as partes', corpo, 'Ver o registro')  # fmt: skip


def registrado(s: Session, registro: Registro, envelope: Envelope):
    corpo = (
        f'A B3 confirmou o registro {registro.numero} ({_contrato(registro)}) sob o número de controle '
        f'{registro.numero_controle_b3}. O contrato e a CPR assinados ficam disponíveis no registro.'
    )
    for pessoa in _todos(registro, envelope):
        _enviar(s, TipoEmail.REGISTRO_B3, registro, pessoa, f'Registro {registro.numero} confirmado na B3', corpo,
                'Ver o registro')  # fmt: skip
