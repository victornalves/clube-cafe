"""Informar problema: uma parte avisa que a outra não cumpriu (tela 31, RN-133).

Variação assumida (1.71): enquanto a ocorrência está aberta, o contrato fica parado e o membro vê "Em ocorrência";
o backoffice fala com as duas partes e encerra com a resolução (acordo, ou o encaminhamento à arbitragem, que roda
fora da plataforma).
"""

from datetime import UTC, date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.domain.estados import Estado
from app.domain.models import ComprovanteRegistro, Ocorrencia, Papel, Registro, TipoPessoa, Usuario
from app.services import avisos, eventos, membros, registros
from app.services.adesao import Arquivo, _validar_arquivo
from app.services.erros import ErroDeNegocio, NaoEncontrado, exigir_papel
from app.services.liquidacao import mes_de_entrega

TIPOS = {
    'vendedor': {
        'pagamento_nao_recebido': 'Não recebi o pagamento no prazo combinado',
        'pagamento_parcial': 'Recebi só uma parte do pagamento',
        'cafe_nao_retirado': 'O comprador não retirou o café do armazém',
        'outro': 'Outro problema',
    },
    'comprador': {
        'sem_entrega': 'Não houve entrega',
        'entrega_parcial': 'A entrega foi parcial',
        'cafe_diferente': 'O café é diferente do combinado',
        'outro': 'Outro problema',
    },
}
ROTULO = {chave: rotulo for tipos in TIPOS.values() for chave, rotulo in tipos.items()}
ABERTOS_A_OCORRENCIA = (Estado.REGISTRADO, Estado.ENTREGUE, Estado.PAGO)


def lado(registro: Registro, membro_id: int) -> str | None:
    if membro_id == registro.vendedor_id:
        return 'vendedor'
    if membro_id == registro.comprador_id:
        return 'comprador'
    return None


def pode_abrir(registro: Registro, hoje: date | None = None) -> str | None:
    """None se dá para informar problema agora; senão, o porquê."""
    if registro.estado not in ABERTOS_A_OCORRENCIA:
        return 'Problemas são informados entre o registro e a liquidação.'
    if registro.ocorrencia_aberta():
        return 'Já há uma ocorrência aberta.'
    if registro.estado == Estado.REGISTRADO and (hoje or date.today()) < mes_de_entrega(registro)[0]:
        return 'Antes do mês de entrega, ainda não há o que cobrar: use os pedidos de ajuste ou distrato.'
    return None


def abrir(
    s: Session, usuario: Usuario, registro_id: int, tipo: str, descricao: str, anexos: list[Arquivo] | None = None
) -> Ocorrencia:
    registro = registros.obter(s, usuario, registro_id)
    eu = membros.do_usuario(s, usuario)
    meu_lado = lado(registro, eu.id)
    if meu_lado is None:
        raise ErroDeNegocio('Só vendedor e comprador informam problema.')
    if motivo := pode_abrir(registro):
        raise ErroDeNegocio(motivo)
    erros = []
    if tipo not in TIPOS[meu_lado]:
        erros.append('Escolha o que aconteceu.')
    if len((descricao or '').strip()) < 10:
        erros.append('Descreva o que aconteceu, com datas se puder.')
    for arquivo in anexos or []:
        erros += _validar_arquivo(arquivo, arquivo.nome)
    if erros:
        raise ErroDeNegocio(' '.join(erros))

    ocorrencia = Ocorrencia(
        tipo=tipo, descricao=descricao.strip(), aberta_por_membro_id=eu.id, aberta_por_usuario_id=usuario.id,
        aberta_em=datetime.now(UTC),
    )  # fmt: skip
    registro.ocorrencias.append(ocorrencia)
    for arquivo in anexos or []:
        registro.comprovantes.append(
            ComprovanteRegistro(
                tipo='ocorrencia', nome_arquivo=arquivo.nome[:200], content_type=arquivo.content_type,
                tamanho=len(arquivo.conteudo), conteudo=arquivo.conteudo, usuario_id=usuario.id,
            )
        )  # fmt: skip
    pela = f' pela {eu.nome}' if eu.tipo_pessoa == TipoPessoa.PJ else ''
    eventos.registrar(
        s, autor=usuario, tipo='ocorrencia_aberta', entidade='registro', entidade_id=registro.id,
        descricao=f'{usuario.nome} informou um problema{pela}: {ROTULO[tipo].lower()}. O contrato fica parado até o '
        'backoffice encerrar a ocorrência',
    )  # fmt: skip
    avisos.ocorrencia_aberta(s, registro, ocorrencia)
    return ocorrencia


def abertas(s: Session, operador: Usuario) -> list[Ocorrencia]:
    exigir_papel(operador, Papel.OPERADOR)
    return list(
        s.scalars(
            select(Ocorrencia)
            .options(selectinload(Ocorrencia.registro), selectinload(Ocorrencia.aberta_por))
            .where(Ocorrencia.encerrada_em.is_(None))
            .order_by(Ocorrencia.aberta_em)
        )
    )


def encerrar(s: Session, operador: Usuario, ocorrencia_id: int, resolucao: str) -> Ocorrencia:
    exigir_papel(operador, Papel.OPERADOR)
    ocorrencia = s.get(Ocorrencia, ocorrencia_id)
    if ocorrencia is None:
        raise NaoEncontrado
    if ocorrencia.encerrada_em:
        raise ErroDeNegocio('Esta ocorrência já foi encerrada.')
    if len((resolucao or '').strip()) < 10:
        raise ErroDeNegocio('Descreva a resolução: o acordo feito, ou o encaminhamento à arbitragem.')
    ocorrencia.resolucao = resolucao.strip()
    ocorrencia.encerrada_por_usuario_id = operador.id
    ocorrencia.encerrada_em = datetime.now(UTC)
    eventos.registrar(
        s, autor=operador, tipo='ocorrencia_encerrada', entidade='registro', entidade_id=ocorrencia.registro_id,
        descricao=f'O backoffice encerrou a ocorrência: {ocorrencia.resolucao}',
    )  # fmt: skip
    avisos.ocorrencia_encerrada(s, ocorrencia.registro, ocorrencia)
    return ocorrencia
