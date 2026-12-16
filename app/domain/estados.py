"""Máquina de estados do registro (docs/maquina-de-estados.md, rev. 3), como dado e não como `if` espalhado.

A camada 2 inteira está declarada, para o modelo não mudar na Fase 1. As transições cobrem o recorte do MVP;
reassinatura e recusa por parte entram depois, acrescentando linhas à tabela.
"""

import enum
from dataclasses import dataclass


class Estado(enum.StrEnum):
    RASCUNHO = 'rascunho'
    PRE_VALIDANDO = 'pre_validando'
    AGUARDANDO_ASSINATURAS = 'aguardando_assinaturas'
    JANELA_EXPIRADA = 'janela_expirada'
    RECUSADO_POR_PARTE = 'recusado_por_parte'
    ASSINADO = 'assinado'
    ENVIANDO_B3 = 'enviando_b3'
    FALHA_B3 = 'falha_b3'
    EM_CORRECAO = 'em_correcao'
    AGUARDANDO_REASSINATURA = 'aguardando_reassinatura'
    REGISTRADO = 'registrado'
    # Pós-registro (telas 10b, 24, 26, 27)
    ENTREGUE = 'entregue'
    PAGO = 'pago'
    LIQUIDADO = 'liquidado'  # as duas partes confirmaram; falta a baixa na B3
    BAIXADO = 'baixado'  # baixa da CPR confirmada pela B3
    DISTRATADO = 'distratado'  # desfeito de comum acordo (tela 30); a CPR é baixada na B3
    CANCELADO = 'cancelado'


class Quem(enum.StrEnum):
    AUTOR = 'autor'
    SISTEMA = 'sistema'
    OPERADOR = 'operador'
    PARTE = 'parte'  # quem age por uma das partes, no pós-registro (o serviço confere qual)


@dataclass(frozen=True)
class Transicao:
    acao: str
    origens: frozenset[Estado]
    destino: Estado
    quem: Quem
    referencia: str


def _t(acao: str, origens: set[Estado], destino: Estado, quem: Quem, referencia: str) -> Transicao:
    return Transicao(acao, frozenset(origens), destino, quem, referencia)


E = Estado
TRANSICOES = [
    _t('descartar', {E.RASCUNHO}, E.CANCELADO, Quem.AUTOR, 'T-01'),
    _t('gerar_envelope', {E.RASCUNHO}, E.PRE_VALIDANDO, Quem.AUTOR, 'T-08'),
    _t('prevalidacao_falhou', {E.PRE_VALIDANDO}, E.RASCUNHO, Quem.SISTEMA, 'T-08'),
    _t('prevalidacao_passou', {E.PRE_VALIDANDO}, E.AGUARDANDO_ASSINATURAS, Quem.SISTEMA, 'T-08'),
    _t('cancelar_envelope', {E.AGUARDANDO_ASSINATURAS}, E.CANCELADO, Quem.AUTOR, 'T-02, RN-71'),
    _t('expirar_janela', {E.AGUARDANDO_ASSINATURAS}, E.JANELA_EXPIRADA, Quem.SISTEMA, 'T-09'),
    _t('reabrir_janela', {E.JANELA_EXPIRADA}, E.AGUARDANDO_ASSINATURAS, Quem.AUTOR, 'T-09, RN-120'),
    _t('cancelar_expirado', {E.JANELA_EXPIRADA}, E.CANCELADO, Quem.AUTOR, 'T-09, RN-120'),
    _t('concluir_assinaturas', {E.AGUARDANDO_ASSINATURAS}, E.ASSINADO, Quem.SISTEMA, ''),
    _t('enviar_b3', {E.ASSINADO}, E.ENVIANDO_B3, Quem.SISTEMA, ''),
    _t('confirmar_b3', {E.ENVIANDO_B3}, E.REGISTRADO, Quem.SISTEMA, ''),
    # Sem CPR, o contrato assinado é registrado no próprio Clube, sem B3 (15/12/2026)
    _t('registrar_no_clube', {E.ASSINADO}, E.REGISTRADO, Quem.SISTEMA, 'Decisão de 15/12/2026'),
    _t('falhar_b3', {E.ENVIANDO_B3}, E.FALHA_B3, Quem.SISTEMA, 'T-05'),
    _t('assumir_correcao', {E.FALHA_B3}, E.EM_CORRECAO, Quem.OPERADOR, ''),
    _t('reenviar', {E.EM_CORRECAO}, E.ENVIANDO_B3, Quem.OPERADOR, 'T-06'),
    _t('cancelar_correcao', {E.EM_CORRECAO}, E.CANCELADO, Quem.OPERADOR, ''),
    # Pós-registro. A amostra (tela 25) entra entre entrega e pagamento quando houver árbitros
    _t('informar_entrega', {E.REGISTRADO}, E.ENTREGUE, Quem.PARTE, 'Tela 24, pendência 1.69'),
    _t('pagamento_adiantado', {E.ENTREGUE}, E.PAGO, Quem.SISTEMA, 'Pendência 1.44'),
    _t('confirmar_pagamento', {E.ENTREGUE}, E.PAGO, Quem.PARTE, 'Tela 26'),
    _t('liquidar', {E.PAGO}, E.LIQUIDADO, Quem.SISTEMA, 'Tela 27, pendência 1.70'),
    _t('baixar_b3', {E.LIQUIDADO}, E.BAIXADO, Quem.SISTEMA, 'Pendências 1.70, 2.10'),
    _t('distratar', {E.REGISTRADO}, E.DISTRATADO, Quem.SISTEMA, 'Tela 30, pendências 1.41, 2.26'),
]
_POR_ACAO = {t.acao: t for t in TRANSICOES}

# Camada 1: o que o membro vê
VISAO_MEMBRO = {
    E.RASCUNHO: 'Rascunho',
    E.PRE_VALIDANDO: 'Rascunho',
    E.AGUARDANDO_ASSINATURAS: 'Aguardando assinaturas',
    E.JANELA_EXPIRADA: 'Aguardando assinaturas',
    E.RECUSADO_POR_PARTE: 'Cancelado',
    E.ASSINADO: 'Assinado',
    E.ENVIANDO_B3: 'Assinado',
    E.FALHA_B3: 'Assinado',
    E.EM_CORRECAO: 'Assinado',
    E.AGUARDANDO_REASSINATURA: 'Aguardando assinaturas',
    E.REGISTRADO: 'Registrado',
    E.ENTREGUE: 'Entregue',
    E.PAGO: 'Pago',
    E.LIQUIDADO: 'Liquidado',
    E.BAIXADO: 'Liquidado',
    E.DISTRATADO: 'Distratado',
    E.CANCELADO: 'Cancelado',
}

NOME_INTERNO = {
    E.RASCUNHO: 'Rascunho',
    E.PRE_VALIDANDO: 'Pré-validando',
    E.AGUARDANDO_ASSINATURAS: 'Aguardando assinaturas',
    E.JANELA_EXPIRADA: 'Janela expirada',
    E.RECUSADO_POR_PARTE: 'Recusado por parte',
    E.ASSINADO: 'Assinado',
    E.ENVIANDO_B3: 'Enviando à B3',
    E.FALHA_B3: 'Falha no envio',
    E.EM_CORRECAO: 'Em correção',
    E.AGUARDANDO_REASSINATURA: 'Aguardando reassinatura',
    E.REGISTRADO: 'Registrado',
    E.ENTREGUE: 'Entregue',
    E.PAGO: 'Pago',
    E.LIQUIDADO: 'Liquidado',  # pela B3, a baixa ainda está pendente (nome_interno)
    E.BAIXADO: 'Baixado na B3',
    E.DISTRATADO: 'Distratado',
    E.CANCELADO: 'Cancelado',
}


def nome_interno(estado: Estado, com_cpr: bool) -> str:
    """Como o backoffice vê. Só com CPR existe baixa na B3 depois da liquidação."""
    if estado == E.LIQUIDADO and com_cpr:
        return 'Liquidado, baixa pendente'
    return NOME_INTERNO[estado]


class TransicaoInvalida(Exception):
    pass


def transicao(acao: str, origem: Estado, quem: Quem) -> Transicao:
    t = _POR_ACAO.get(acao)
    if t is None:
        raise TransicaoInvalida(f'Ação desconhecida: {acao}')
    if origem not in t.origens:
        raise TransicaoInvalida(f'{acao} não é permitido a partir de {origem}')
    if quem != t.quem:
        raise TransicaoInvalida(f'{acao} é ação de {t.quem}, não de {quem}')
    return t


def acoes_possiveis(origem: Estado, quem: Quem) -> list[str]:
    return [t.acao for t in TRANSICOES if origem in t.origens and t.quem == quem]
