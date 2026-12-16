"""Pós-registro: entrega no armazém, pagamento e liquidação (telas 10b, 24, 26 e 27).

Variações assumidas, até o cliente responder: o vendedor informa a entrega e anexa o recibo do armazém (1.69);
só o vendedor confirma o pagamento, e pagamento parcial deixa saldo em aberto (tela 26); as duas partes confirmam a
liquidação por um aceite simples, sem certificado, e a baixa na B3 sai automática pela integração (1.70, 2.10).
A amostra (tela 25) entra entre a entrega e o pagamento quando houver árbitros.
"""

import calendar
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session, undefer

from app.domain.catalogos import MESES
from app.domain.estados import Estado, Quem
from app.domain.formatos import formatar_inteiro, formatar_reais
from app.domain.models import (
    AceiteRegistro,
    ComprovanteRegistro,
    Membro,
    Pagamento,
    Papel,
    Registro,
    TipoPessoa,
    Usuario,
)
from app.services import avisos, eventos, membros, registros
from app.services.adesao import Arquivo, _validar_arquivo
from app.services.erros import ErroDeNegocio, NaoEncontrado
from app.services.registros import transicionar

LIQUIDACAO = 'liquidacao'


@dataclass
class DadosEntrega:
    entregue_em: date | None
    sacas: int | None
    recibo: str
    arquivo: Arquivo | None


@dataclass
class DadosPagamento:
    valor: Decimal | None
    recebido_em: date | None
    identificacao: str = ''


def _agora() -> datetime:
    return datetime.now(UTC)


def mes_de_entrega(registro: Registro) -> tuple[date, date]:
    ultimo = calendar.monthrange(registro.entrega_ano, registro.entrega_mes)[1]
    return date(registro.entrega_ano, registro.entrega_mes, 1), date(registro.entrega_ano, registro.entrega_mes, ultimo)


def _mes_por_extenso(registro: Registro) -> str:
    return f'{MESES[registro.entrega_mes - 1]} de {registro.entrega_ano}'


def total_pago(registro: Registro) -> Decimal:
    return sum((p.valor for p in registro.pagamentos), Decimal(0))


def adiantado(registro: Registro) -> Decimal:
    return registro.valor_adiantado or Decimal(0) if registro.pagamento_adiantado else Decimal(0)


def saldo(registro: Registro) -> Decimal:
    """O que falta pagar: o valor do contrato menos o adiantado antes do registro e os recebimentos confirmados."""
    return registro.valor_total - adiantado(registro) - total_pago(registro)


def aceites(registro: Registro) -> dict[int, AceiteRegistro]:
    return {a.membro_id: a for a in registro.aceites if a.tipo == LIQUIDACAO}


def faltam_confirmar(registro: Registro) -> list[Membro]:
    feitos = aceites(registro)
    return [m for m in (registro.vendedor, registro.comprador) if m.id not in feitos]


def _sem_ocorrencia(registro: Registro):
    if registro.ocorrencia_aberta():
        raise ErroDeNegocio('Há uma ocorrência aberta: o contrato fica parado até o backoffice encerrar.')


def _como_vendedor(s: Session, usuario: Usuario, registro: Registro, acao: str) -> Membro:
    _sem_ocorrencia(registro)
    eu = membros.do_usuario(s, usuario)
    if eu.id != registro.vendedor_id:
        raise ErroDeNegocio(f'Só o vendedor {acao}.')
    return eu


# Entrega (tela 24)


def quando_pode_entregar(registro: Registro, hoje: date | None = None) -> str | None:
    """None se a entrega já pode ser informada; senão, o porquê, para a tela explicar."""
    inicio, _ = mes_de_entrega(registro)
    if (hoje or date.today()) < inicio:
        return f'A entrega pode ser informada a partir de {inicio:%d/%m/%Y}, no mês combinado.'
    return None


def informar_entrega(s: Session, usuario: Usuario, registro_id: int, dados: DadosEntrega, hoje: date | None = None):
    hoje = hoje or date.today()
    registro = registros.obter(s, usuario, registro_id)
    if registro.estado != Estado.REGISTRADO:
        raise ErroDeNegocio('A entrega só pode ser informada num contrato já registrado.')
    _como_vendedor(s, usuario, registro, 'informa a entrega')
    if motivo := quando_pode_entregar(registro, hoje):
        raise ErroDeNegocio(f'{motivo} Antes disso, só por liquidação antecipada.')

    inicio, fim = mes_de_entrega(registro)
    erros = []
    if dados.entregue_em is None:
        erros.append('Informe a data da entrega.')
    elif not inicio <= dados.entregue_em <= min(fim, hoje):
        erros.append(f'A data precisa estar entre {inicio:%d/%m/%Y} e {min(fim, hoje):%d/%m/%Y}: no mês combinado, '
                     'e não no futuro.')  # fmt: skip
    if dados.sacas != registro.sacas:
        erros.append(
            f'O combinado são {formatar_inteiro(registro.sacas)} sacas. Entrega parcial ou a mais ainda não é tratada '
            'aqui: vai virar "informar problema" ou "pedir ajuste".'
        )
    if not (dados.recibo or '').strip():
        erros.append('Informe o número do recibo do armazém ou do certificado de depósito.')
    if dados.arquivo is None:
        erros.append('Anexe o recibo do armazém.')
    else:
        erros += _validar_arquivo(dados.arquivo, 'Recibo')
    if erros:
        raise ErroDeNegocio(' '.join(erros))

    registro.entregue_em = dados.entregue_em
    registro.sacas_entregues = dados.sacas
    registro.recibo_armazem = dados.recibo.strip()
    registro.comprovantes.append(
        ComprovanteRegistro(
            tipo='recibo_entrega', nome_arquivo=dados.arquivo.nome[:200], content_type=dados.arquivo.content_type,
            tamanho=len(dados.arquivo.conteudo), conteudo=dados.arquivo.conteudo, usuario_id=usuario.id,
        )
    )  # fmt: skip
    transicionar(
        s, registro, 'informar_entrega', Quem.PARTE, autor=usuario,
        descricao=f'{usuario.nome} informou a entrega de {formatar_inteiro(dados.sacas)} sacas no {registro.armazem} '
        f'em {dados.entregue_em:%d/%m/%Y} (recibo {registro.recibo_armazem})',
    )  # fmt: skip
    avisos.entrega(s, registro)
    if registro.pagamento_adiantado and saldo(registro) <= 0:
        transicionar(
            s, registro, 'pagamento_adiantado', Quem.SISTEMA, autor=None,
            descricao='O pagamento foi adiantado integralmente ao vendedor (marcado no registro): a etapa de '
            'pagamento foi pulada',
        )  # fmt: skip
    return registro


# Pagamento (tela 26)


def confirmar_pagamento(
    s: Session, usuario: Usuario, registro_id: int, dados: DadosPagamento, hoje: date | None = None
):
    hoje = hoje or date.today()
    registro = registros.obter(s, usuario, registro_id)
    if registro.estado != Estado.ENTREGUE:
        raise ErroDeNegocio('O pagamento é confirmado depois da entrega.')
    _como_vendedor(s, usuario, registro, 'confirma o recebimento do pagamento')
    aberto = saldo(registro)
    erros = []
    if not dados.valor or dados.valor <= 0:
        erros.append('Informe o valor recebido.')
    elif dados.valor > aberto:
        erros.append(f'O valor passa do saldo em aberto, R$ {formatar_reais(aberto)}.')
    if dados.recebido_em is None or dados.recebido_em > hoje:
        erros.append('Informe a data do recebimento; ela não pode ser futura.')
    if erros:
        raise ErroDeNegocio(' '.join(erros))

    valor = dados.valor.quantize(Decimal('0.01'))
    registro.pagamentos.append(
        Pagamento(valor=valor, recebido_em=dados.recebido_em, identificacao=(dados.identificacao or '').strip() or None,
                  usuario_id=usuario.id)
    )  # fmt: skip
    restante = aberto - valor
    descricao = f'{usuario.nome} confirmou o recebimento de R$ {formatar_reais(valor)} em {dados.recebido_em:%d/%m/%Y}'
    if restante > 0:
        eventos.registrar(
            s, autor=usuario, tipo='pagamento_recebido', entidade='registro', entidade_id=registro.id,
            descricao=f'{descricao}. Saldo em aberto: R$ {formatar_reais(restante)}',
            dados={'valor': str(valor), 'saldo': str(restante)},
        )  # fmt: skip
    else:
        transicionar(
            s, registro, 'confirmar_pagamento', Quem.PARTE, autor=usuario,
            descricao=f'{descricao}. Pagamento completo', dados={'valor': str(valor)},
        )  # fmt: skip
    avisos.pagamento(s, registro, valor, restante)
    return registro


# Liquidação (tela 27)


def confirmar_liquidacao(s: Session, usuario: Usuario, registro_id: int) -> Registro:
    registro = registros.obter(s, usuario, registro_id)
    if registro.estado != Estado.PAGO:
        raise ErroDeNegocio('A liquidação é confirmada depois da entrega e do pagamento.')
    _sem_ocorrencia(registro)
    vinculo = membros.vinculo_ativo(s, usuario)
    eu = vinculo.membro
    if eu.id not in (registro.vendedor_id, registro.comprador_id):
        raise ErroDeNegocio('Só vendedor e comprador confirmam a liquidação.')
    if not vinculo.assina:
        raise ErroDeNegocio(f'Só quem assina por {eu.nome} confirma a liquidação.')
    if eu.id in aceites(registro):
        raise ErroDeNegocio(f'{eu.nome} já confirmou a liquidação.')

    registro.aceites.append(AceiteRegistro(tipo=LIQUIDACAO, membro_id=eu.id, usuario_id=usuario.id, em=_agora()))
    pela = f' pela {eu.nome}' if eu.tipo_pessoa == TipoPessoa.PJ else ''
    eventos.registrar(
        s, autor=usuario, tipo='liquidacao_confirmada', entidade='registro', entidade_id=registro.id,
        descricao=f'{usuario.nome} confirmou a liquidação{pela}: contrato cumprido',
    )  # fmt: skip
    if faltam := faltam_confirmar(registro):
        avisos.falta_confirmar_liquidacao(s, registro, faltam[0], eu)
        return registro
    transicionar(
        s, registro, 'liquidar', Quem.SISTEMA, autor=None,
        descricao='Contrato cumprido: as duas partes confirmaram a liquidação.'
        + (' Baixa da CPR pedida à B3' if registro.com_cpr else ''),
    )  # fmt: skip
    avisos.liquidado(s, registro)
    return registro


# Comprovantes


def comprovante(s: Session, usuario: Usuario, comprovante_id: int) -> ComprovanteRegistro:
    """Quem vê o registro vê os comprovantes dele; o backoffice vê todos."""
    c = s.scalar(
        select(ComprovanteRegistro)
        .options(undefer(ComprovanteRegistro.conteudo))
        .where(ComprovanteRegistro.id == comprovante_id)
    )
    if c is None:
        raise NaoEncontrado
    if usuario.papel != Papel.OPERADOR:
        registros.obter(s, usuario, c.registro_id)
    return c
