"""E-mails do registro: pedido de assinatura, envelope assinado e registro (na B3 com CPR, ou no Clube).

Vão para cada pessoa que assina (numa empresa, todas as que assinam por ela) e para quem criou o registro, mesmo
que só opere. O link leva ao detalhe, que pede login.
"""

from datetime import datetime
from decimal import Decimal

from sqlalchemy.orm import Session

from app.domain.formatos import formatar_inteiro, formatar_reais
from app.domain.models import (
    Assinatura,
    Envelope,
    Membro,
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


def papel(p: PapelNoRegistro, com_cpr: bool) -> str:
    return PAPEL[p] if com_cpr or p == PapelNoRegistro.CORRETOR else p.value


DOCUMENTO = {TipoDocumento.CONTRATO: 'o contrato', TipoDocumento.CPR: 'a CPR'}


def _hora(momento: datetime) -> str:
    return momento.astimezone().strftime('%d/%m/%Y, às %H:%M')


def _objeto(registro: Registro) -> str:
    valor = f', R$ {formatar_reais(registro.valor_total)}' if registro.valor_total else ''
    return f'{formatar_inteiro(registro.sacas or 0)} sacas de café{valor}'


def _contrato(registro: Registro) -> str:
    return f'{registro.vendedor.nome} vende a {registro.comprador.nome} {_objeto(registro)}'


def _enviar(
    s: Session,
    tipo: TipoEmail,
    registro: Registro,
    para: Usuario,
    assunto: str,
    corpo: str,
    rotulo: str = 'Ver o registro',
    link: str | None = None,
):
    emails.enviar(
        s,
        tipo,
        para_nome=para.nome,
        para_email=para.email,
        assunto=assunto,
        corpo=corpo,
        link=link or f'/registros/{registro.id}',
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
            f'Você assina {docs}{_pela(a)} como {papel(a.papel, registro.com_cpr)}. {prazo}'
        )
        _enviar(s, TipoEmail.REGISTRO_ASSINATURA, registro, a.usuario, f'Assine o registro {registro.numero}', corpo,
                'Abrir e assinar', link=f'/registros/{registro.id}/assinar')  # fmt: skip
    if all(a.usuario_id != autor.id for a in envelope.assinaturas):
        corpo = (
            f'Você {acao} o registro {registro.numero}: {_contrato(registro)}. Você não assina; '
            f'as partes foram avisadas por e-mail. {prazo}'
        )
        _enviar(s, TipoEmail.REGISTRO_ASSINATURA, registro, autor, f'Registro {registro.numero} enviado para assinatura',
                corpo, 'Acompanhar o registro')  # fmt: skip


def envelope_assinado(s: Session, registro: Registro, envelope: Envelope):
    corpo = f'Todas as partes assinaram o registro {registro.numero}: {_contrato(registro)}. ' + (
        'O registro da CPR na B3 está em processamento; você não precisa fazer nada. '
        'Avisamos de novo quando a B3 confirmar.'
        if registro.com_cpr
        else 'O contrato já vale e fica registrado no Clube.'
    )
    for pessoa in _todos(registro, envelope):
        _enviar(s, TipoEmail.REGISTRO_ASSINADO, registro, pessoa,
                f'Registro {registro.numero} assinado por todas as partes', corpo, 'Ver o registro')  # fmt: skip


def registrado(s: Session, registro: Registro, envelope: Envelope):
    if registro.com_cpr:
        assunto = f'Registro {registro.numero} confirmado na B3'
        corpo = (
            f'A B3 confirmou o registro {registro.numero} ({_contrato(registro)}) sob o número de controle '
            f'{registro.numero_controle_b3}. O contrato e a CPR assinados ficam disponíveis no registro.'
        )
    else:
        assunto = f'Contrato {registro.numero} registrado no Clube'
        corpo = (
            f'O contrato {registro.numero} ({_contrato(registro)}) foi assinado por todas as partes e está registrado '
            'no Clube do Café. O contrato assinado fica disponível no registro.'
        )
    for pessoa in _todos(registro, envelope):
        _enviar(s, TipoEmail.REGISTRO_B3, registro, pessoa, assunto, corpo, 'Ver o registro')


# Pós-registro (telas 24, 26, 27)


def _envelope(registro: Registro) -> Envelope:
    return registro.envelopes[-1]


def _para_todos(s: Session, tipo: TipoEmail, registro: Registro, assunto: str, corpo: str, rotulo='Ver o registro'):
    for pessoa in _todos(registro, _envelope(registro)):
        _enviar(s, tipo, registro, pessoa, assunto, corpo, rotulo)


def entrega(s: Session, registro: Registro):
    pagamento = (
        'O pagamento foi marcado como adiantado, então o contrato segue direto para a liquidação.'
        if registro.pagamento_adiantado
        else 'Agora o comprador paga, fora da plataforma, e o vendedor confirma o recebimento aqui.'
    )
    corpo = (
        f'{registro.vendedor.nome} informou a entrega de {formatar_inteiro(registro.sacas_entregues)} sacas no '
        f'{registro.armazem} em {registro.entregue_em:%d/%m/%Y}, recibo {registro.recibo_armazem}, do registro '
        f'{registro.numero}. {pagamento}'
    )
    _para_todos(s, TipoEmail.REGISTRO_ENTREGA, registro, f'Registro {registro.numero}: entrega informada', corpo)


def pagamento(s: Session, registro: Registro, valor: Decimal, restante: Decimal):
    if restante > 0:
        situacao = f'Ainda falta receber R$ {formatar_reais(restante)}.'
    else:
        situacao = 'Pagamento completo. Agora vendedor e comprador confirmam a liquidação.'
    corpo = (
        f'{registro.vendedor.nome} confirmou o recebimento de R$ {formatar_reais(valor)} do registro '
        f'{registro.numero}. {situacao}'
    )
    rotulo = 'Ver o registro' if restante > 0 else 'Confirmar a liquidação'
    _para_todos(s, TipoEmail.REGISTRO_PAGAMENTO, registro, f'Registro {registro.numero}: pagamento recebido', corpo,
                rotulo)  # fmt: skip


def falta_confirmar_liquidacao(s: Session, registro: Registro, falta: Membro, ja: Membro):
    corpo = (
        f'{ja.nome} confirmou a liquidação do registro {registro.numero}: o contrato foi cumprido. Falta '
        f'{falta.nome} confirmar.' + (' Depois disso, o Clube pede a baixa da CPR na B3.' if registro.com_cpr else '')
    )
    for v in falta.signatarios():
        _enviar(s, TipoEmail.REGISTRO_LIQUIDACAO, registro, v.usuario,
                f'Registro {registro.numero}: confirme a liquidação', corpo, 'Confirmar a liquidação')  # fmt: skip


def liquidado(s: Session, registro: Registro):
    corpo = f'Vendedor e comprador confirmaram a liquidação do registro {registro.numero}: {_contrato(registro)}. ' + (
        'O Clube pediu a baixa da CPR na B3; avisamos quando ela for confirmada.'
        if registro.com_cpr
        else 'O contrato está encerrado.'
    )
    _para_todos(s, TipoEmail.REGISTRO_LIQUIDACAO, registro, f'Registro {registro.numero} liquidado', corpo)


def baixado(s: Session, registro: Registro):
    corpo = (
        f'A B3 confirmou a baixa da CPR do registro {registro.numero} ({registro.numero_controle_b3}). '
        'O contrato está encerrado.'
    )
    _para_todos(
        s, TipoEmail.REGISTRO_LIQUIDACAO, registro, f'Registro {registro.numero}: baixa confirmada na B3', corpo
    )


# Ajustes e saídas (telas 23, 28 a 31)


def _pedido(p) -> tuple[str, str]:
    from app.services import pedidos

    return pedidos.ROTULO[p.tipo], pedidos.resumo(p)


def pedido_proposto(s: Session, p, outra: Membro):
    rotulo, texto = _pedido(p)
    motivo = f' Motivo: {p.motivo}' if p.motivo else ''
    corpo = (
        f'{p.proposto_por.nome} propôs {rotulo.lower()} no registro {p.registro.numero} ({p.numero}): {texto}.{motivo} '
        f'Quem assina por {outra.nome} aceita ou recusa na plataforma.'
    )
    for v in outra.signatarios():
        _enviar(s, TipoEmail.REGISTRO_PEDIDO, p.registro, v.usuario, f'{p.numero}: {rotulo.lower()} proposto',
                corpo, 'Responder ao pedido')  # fmt: skip


def pedido_respondido(s: Session, p):
    rotulo, texto = _pedido(p)
    registro = p.registro
    if p.situacao == 'recusado':
        motivo = f' Motivo: {p.motivo_recusa}' if p.motivo_recusa else ''
        corpo = f'O pedido {p.numero} ({rotulo.lower()}: {texto}) foi recusado.{motivo} O contrato segue como estava.'
        for v in p.proposto_por.signatarios():
            _enviar(s, TipoEmail.REGISTRO_PEDIDO, registro, v.usuario, f'{p.numero}: pedido recusado', corpo)
        return
    documento = 'o distrato' if p.tipo == 'distrato' else 'o aditivo'
    corpo = (
        f'O pedido {p.numero} ({rotulo.lower()}: {texto}) foi aceito. Agora todos os que assinam pelas partes '
        f'assinam {documento} na plataforma.'
    )
    for a in p.envelope.assinaturas:
        _enviar(s, TipoEmail.REGISTRO_PEDIDO, registro, a.usuario, f'{p.numero}: assine {documento}', corpo,
                'Abrir e assinar')  # fmt: skip


def pedido_assinado(s: Session, p):
    rotulo, texto = _pedido(p)
    efeito = (
        (
            'O contrato está distratado e o Clube pediu a baixa da CPR na B3.'
            if p.registro.com_cpr
            else 'O contrato está distratado.'
        )
        if p.tipo == 'distrato'
        else 'A mudança já vale no contrato.'
    )
    corpo = f'{rotulo} {p.numero} assinado por todos no registro {p.registro.numero}: {texto}. {efeito}'
    for pessoa in {a.usuario_id: a.usuario for a in p.envelope.assinaturas}.values():
        _enviar(s, TipoEmail.REGISTRO_PEDIDO, p.registro, pessoa, f'{p.numero}: assinado', corpo)


def ocorrencia_aberta(s: Session, registro: Registro, o):
    from app.services.ocorrencias import ROTULO

    corpo = (
        f'{o.aberta_por.nome} informou um problema no registro {registro.numero}: {ROTULO[o.tipo].lower()}. '
        f'"{o.descricao}" O backoffice do Clube fala com as duas partes em até 2 dias úteis e tenta um acordo; sem '
        'acordo, a disputa vai para a arbitragem prevista no contrato. Até lá, o contrato fica parado.'
    )
    _para_todos(s, TipoEmail.REGISTRO_OCORRENCIA, registro, f'Registro {registro.numero}: problema informado', corpo)


def ocorrencia_encerrada(s: Session, registro: Registro, o):
    corpo = (
        f'O backoffice do Clube encerrou a ocorrência do registro {registro.numero}: {o.resolucao} '
        'O contrato volta a seguir o caminho normal.'
    )
    _para_todos(s, TipoEmail.REGISTRO_OCORRENCIA, registro, f'Registro {registro.numero}: ocorrência encerrada', corpo)
