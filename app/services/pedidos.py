"""Ajustes e saídas do contrato registrado: liquidação antecipada, prorrogação ou ajuste, troca de partes e
distrato (telas 23, 28, 29 e 30).

O rito é o mesmo para os quatro: uma parte propõe, a outra aceita ou recusa (aceite de quem assina por ela) e, se
aceitar, todos os que assinam pelas partes assinam o aditivo ou o distrato. Assinado, a mudança vale.

Variações assumidas, até o cliente e o escritório responderem:
- Aditamento na B3 está fora do MVP: o aditivo muda o contrato na plataforma, e a CPR registrada não muda (RN-77).
- Antecipar não muda o preço (tela 28). Quantidade: até 5% para mais ou para menos (tela 29).
- Troca só do comprador, por aditivo: trocar o vendedor muda o emitente da CPR, o que pede distrato e registro novo.
- Distrato pela diferença de mercado, pago fora da plataforma; assinado, a CPR é baixada na B3 (1.41, 2.26).
"""

import hashlib
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from sqlalchemy.orm import Session

from app.config import config
from app.domain.catalogos import MESES
from app.domain.estados import Estado, Quem
from app.domain.formatos import formatar_documento, formatar_inteiro, formatar_reais
from app.domain.models import (
    Assinatura,
    Documento,
    Envelope,
    Membro,
    PapelNoRegistro,
    Pedido,
    Registro,
    SituacaoEnvelope,
    TipoDocumento,
    TipoPessoa,
    Usuario,
)
from app.services import armazens, avisos, eventos, membros, registros
from app.services.erros import ErroDeNegocio, NaoEncontrado
from app.services.registros import transicionar

ROTULO = {
    'antecipacao': 'Liquidação antecipada',
    'ajuste': 'Prorrogação ou ajuste',
    'troca_partes': 'Troca de partes',
    'distrato': 'Distrato',
}
SITUACAO = {
    'aguardando_resposta': 'Aguardando resposta',
    'recusado': 'Recusado',
    'cancelado': 'Cancelado por quem propôs',
    'em_assinatura': 'Aceito, em assinatura',
    'assinado': 'Assinado',
}
QUEM_PAGA = {'vendedor': 'O vendedor paga ao comprador', 'comprador': 'O comprador paga ao vendedor',
             'ninguem': 'Ninguém paga'}  # fmt: skip
TOLERANCIA_QUANTIDADE = Decimal('0.05')
SEM_ADITAMENTO = 'A CPR registrada na B3 não muda: o aditamento na B3 está fora do MVP.'


@dataclass
class DadosPedido:
    tipo: str
    motivo: str = ''
    # antecipação e ajuste
    entrega_mes: int | None = None
    entrega_ano: int | None = None
    regiao: str | None = None
    armazem: str | None = None
    sacas: int | None = None
    # troca de partes (só o comprador)
    entra_membro_id: int | None = None
    # distrato
    preco_referencia: Decimal | None = None
    quem_paga: str | None = None


def _agora() -> datetime:
    return datetime.now(UTC)


def _mes(mes: int, ano: int) -> str:
    return f'{MESES[mes - 1]} de {ano}'


def em_aberto(registro: Registro) -> list[str]:
    """Por que não dá para propor nada agora (vazio se dá)."""
    if registro.estado != Estado.REGISTRADO:
        return ['Ajustes e saídas valem para contrato registrado, antes da entrega.']
    if registro.ocorrencia_aberta():
        return ['Há uma ocorrência aberta: o contrato fica parado até o backoffice encerrar.']
    if p := registro.pedido_aberto():
        return [f'Já há um pedido em andamento ({p.numero}): ele precisa terminar antes de outro.']
    return []


def antecipacao_possivel(registro: Registro, hoje: date | None = None) -> bool:
    hoje = hoje or date.today()
    return (hoje.year, hoje.month) < (registro.entrega_ano, registro.entrega_mes)


def _validar(s: Session, registro: Registro, d: DadosPedido, hoje: date) -> tuple[dict, list[str]]:
    """Confere a proposta e devolve os dados que ficam no pedido."""
    erros: list[str] = []
    dados: dict = {}
    atual = (registro.entrega_ano, registro.entrega_mes)
    if d.tipo == 'antecipacao':
        if not antecipacao_possivel(registro, hoje):
            erros.append('Já estamos no mês de entrega: não há o que antecipar.')
        elif not d.entrega_mes or not d.entrega_ano:
            erros.append('Escolha o novo mês de entrega.')
        elif not (hoje.year, hoje.month) <= (d.entrega_ano, d.entrega_mes) < atual:
            erros.append('O novo mês precisa ser antes do combinado e não pode já ter passado.')
        else:
            dados = {'entrega_mes': d.entrega_mes, 'entrega_ano': d.entrega_ano}
    elif d.tipo == 'ajuste':
        if d.entrega_mes and d.entrega_ano and (d.entrega_ano, d.entrega_mes) != atual:
            if (d.entrega_ano, d.entrega_mes) < (hoje.year, hoje.month):
                erros.append('O novo prazo não pode estar no passado.')
            elif (d.entrega_ano, d.entrega_mes) < atual:
                erros.append('Para entregar antes do combinado, use "liquidação antecipada".')
            else:
                dados |= {'entrega_mes': d.entrega_mes, 'entrega_ano': d.entrega_ano}
        if d.armazem and d.armazem != registro.armazem:
            novo = armazens.ativo_por_nome(s, d.regiao, d.armazem)
            if novo is None:
                erros.append('Escolha um armazém credenciado e ativo.')
            else:
                dados |= {'regiao': novo.regiao, 'armazem': novo.nome}
        if d.sacas and d.sacas != registro.sacas:
            variacao = abs(Decimal(d.sacas - registro.sacas)) / registro.sacas
            if variacao > TOLERANCIA_QUANTIDADE:
                erros.append(f'A quantidade pode variar até 5%: entre {formatar_inteiro(int(registro.sacas * 0.95))} e '
                             f'{formatar_inteiro(int(registro.sacas * 1.05))} sacas.')  # fmt: skip
            else:
                dados |= {'sacas': d.sacas}
        if not dados and not erros:
            erros.append('Mude pelo menos o prazo, o armazém ou a quantidade.')
    elif d.tipo == 'troca_partes':
        entra = next((m for m in membros.selecionaveis(s) if m.id == d.entra_membro_id), None)
        if entra is None:
            erros.append('Escolha quem assume: um membro ativo, com os termos aceitos.')
        elif entra.id in registro.membro_ids():
            erros.append('Quem assume não pode já ser parte do contrato.')
        else:
            dados = {'sai': 'comprador', 'entra': entra.nome}
    elif d.tipo == 'distrato':
        if not d.preco_referencia or d.preco_referencia <= 0:
            erros.append('Informe o preço de referência de hoje, por saca.')
        if d.quem_paga not in QUEM_PAGA:
            erros.append('Escolha quem paga.')
        if not erros:
            valor = (
                Decimal(0)
                if d.quem_paga == 'ninguem'
                else abs(d.preco_referencia - registro.preco_saca) * registro.sacas
            )
            dados = {'preco_referencia': str(d.preco_referencia.quantize(Decimal('0.01'))), 'quem_paga': d.quem_paga,
                     'valor': str(valor.quantize(Decimal('0.01')))}  # fmt: skip
    else:
        erros.append('Tipo de pedido desconhecido.')
    return dados, erros


def resumo(p: Pedido, registro: Registro | None = None) -> str:
    """Uma linha com o que muda, para o e-mail, a linha do tempo e o cartão. A tela passa o registro já carregado."""
    d, r = p.dados, registro or p.registro
    if p.tipo in ('antecipacao', 'ajuste'):
        partes = []
        if 'entrega_mes' in d:
            partes.append(f'entrega em {_mes(d["entrega_mes"], d["entrega_ano"])}')
        if 'armazem' in d:
            partes.append(f'no {d["armazem"]}')
        if 'sacas' in d:
            partes.append(f'{formatar_inteiro(d["sacas"])} sacas')
        return ', '.join(partes)
    if p.tipo == 'troca_partes':
        return f'{d["entra"]} assume no lugar de {r.comprador.nome if p.situacao != "assinado" else p.sai.nome}'
    quem = QUEM_PAGA[d['quem_paga']].lower()
    valor = f', R$ {formatar_reais(Decimal(d["valor"]))}' if d['quem_paga'] != 'ninguem' else ''
    return f'desfazer o contrato; {quem}{valor}'


def clausulas(p: Pedido, registro: Registro | None = None) -> list[str]:
    d, r = p.dados, registro or p.registro
    if p.tipo in ('antecipacao', 'ajuste'):
        itens = []
        if 'entrega_mes' in d:
            itens.append(f'O prazo de entrega passa de {_mes(r.entrega_mes, r.entrega_ano)} para '
                         f'{_mes(d["entrega_mes"], d["entrega_ano"])}, em qualquer dia do mês.')  # fmt: skip
        if 'armazem' in d:
            itens.append(f'O local de entrega passa de {r.armazem} para {d["armazem"]} ({d["regiao"]}).')
        if 'sacas' in d:
            novo = Decimal(d['sacas']) * r.preco_saca
            itens.append(f'A quantidade passa de {formatar_inteiro(r.sacas)} para {formatar_inteiro(d["sacas"])} sacas de '
                         f'60 kg, ao mesmo preço por saca, e o valor total para R$ {formatar_reais(novo)}.')  # fmt: skip
        itens.append('Ficam mantidas as demais condições do contrato, inclusive o preço por saca.')
        if r.com_cpr:
            itens.append(SEM_ADITAMENTO)
        return itens
    if p.tipo == 'troca_partes':
        entra = p.entra
        return [
            (
                f'{entra.nome}, inscrita no {"CNPJ" if entra.tipo_pessoa == TipoPessoa.PJ else "CPF"} sob o nº '
                f'{formatar_documento(entra.documento)}, assume a posição de COMPRADOR no lugar de {r.comprador.nome}, '
                'com todos os direitos e obrigações do contrato.'
            ),
            f'{r.comprador.nome} deixa o contrato, sem nada a receber ou a pagar por ele.',
            *([SEM_ADITAMENTO] if r.com_cpr else []),
        ]
    quem = QUEM_PAGA[d['quem_paga']]
    calculo = (
        f'{quem}, fora da plataforma, o valor de R$ {formatar_reais(Decimal(d["valor"]))}: a diferença entre o preço do '
        f'contrato (R$ {formatar_reais(r.preco_saca)}) e o de referência de hoje (R$ '
        f'{formatar_reais(Decimal(d["preco_referencia"]))}), vezes {formatar_inteiro(r.sacas)} sacas.'
        if d['quem_paga'] != 'ninguem'
        else 'Nenhuma das partes paga nada à outra.'
    )
    return [
        f'As partes desfazem de comum acordo o contrato nº {r.numero}. Nenhuma entrega será feita.',
        calculo,
        (
            'Assinado este distrato, o Clube pede a baixa da CPR na B3 e as partes nada mais têm a reclamar sobre o '
            'contrato.'
            if r.com_cpr
            else 'Assinado este distrato, as partes nada mais têm a reclamar sobre o contrato.'
        ),
    ]


def _documento(p: Pedido, signatarios: list[str]) -> Documento:
    from app.services import documentos

    distrato = p.tipo == 'distrato'
    r = p.registro
    contexto = {
        'titulo': 'Distrato' if distrato else ('Aditivo de troca de partes' if p.tipo == 'troca_partes' else 'Aditivo'),
        'numero': p.numero,
        'contrato': r.numero,
        'controle': r.numero_controle_b3,
        'emissao': date.today().strftime('%d/%m/%Y'),
        'vendedor': r.vendedor.nome,
        'comprador': r.comprador.nome,
        'entra': p.entra.nome if p.entra else None,
        'clausulas': clausulas(p),
        'motivo': p.motivo,
        'conclusao': 'E, por estarem de acordo, assinam eletronicamente (assinatura simulada no MVP).',
        'signatarios': signatarios,
    }
    pdf = documentos.renderizar('aditivo.html', contexto)
    tipo = TipoDocumento.DISTRATO if distrato else TipoDocumento.ADITIVO
    return Documento(tipo=tipo, pdf=pdf, sha256=hashlib.sha256(pdf).hexdigest())


def _parte_do_registro(registro: Registro, eu: Membro) -> str:
    if eu.id == registro.vendedor_id:
        return 'vendedor'
    if eu.id == registro.comprador_id:
        return 'comprador'
    raise ErroDeNegocio('Só vendedor e comprador fazem pedidos sobre o contrato.')


def _evento(s, usuario, registro, tipo, descricao, **dados):
    eventos.registrar(s, autor=usuario, tipo=tipo, entidade='registro', entidade_id=registro.id, descricao=descricao,
                      dados=dados)  # fmt: skip


def propor(s: Session, usuario: Usuario, registro_id: int, d: DadosPedido, hoje: date | None = None) -> Pedido:
    hoje = hoje or date.today()
    registro = registros.obter(s, usuario, registro_id)
    eu = membros.do_usuario(s, usuario)
    _parte_do_registro(registro, eu)
    if erros := em_aberto(registro):
        raise ErroDeNegocio(' '.join(erros))
    dados, erros = _validar(s, registro, d, hoje)
    if erros:
        raise ErroDeNegocio(' '.join(erros))
    pedido = Pedido(
        tipo=d.tipo, situacao='aguardando_resposta', proposto_por_membro_id=eu.id, proposto_por_usuario_id=usuario.id,
        motivo=(d.motivo or '').strip() or None, dados=dados, criado_em=_agora(),
        entra_membro_id=d.entra_membro_id if d.tipo == 'troca_partes' else None,
        sai_membro_id=registro.comprador_id if d.tipo == 'troca_partes' else None,
    )  # fmt: skip
    registro.pedidos.append(pedido)
    s.flush()
    pedido.numero = f'{"DST" if d.tipo == "distrato" else "ADT"}-{hoje.year}-{pedido.id:04d}'
    pela = f' pela {eu.nome}' if eu.tipo_pessoa == TipoPessoa.PJ else ''
    _evento(s, usuario, registro, 'pedido_proposto',
            f'{usuario.nome} propôs {ROTULO[d.tipo].lower()}{pela} ({pedido.numero}): {resumo(pedido)}',
            pedido=pedido.numero)  # fmt: skip
    avisos.pedido_proposto(s, pedido, _outra_parte(registro, eu))
    return pedido


def _outra_parte(registro: Registro, eu: Membro) -> Membro:
    return registro.comprador if eu.id == registro.vendedor_id else registro.vendedor


def obter(s: Session, usuario: Usuario, pedido_id: int) -> Pedido:
    pedido = s.get(Pedido, pedido_id)
    if pedido is None:
        raise NaoEncontrado
    registros.obter(s, usuario, pedido.registro_id)  # mesmo isolamento do registro
    return pedido


def responder(s: Session, usuario: Usuario, pedido_id: int, aceitar: bool, motivo_recusa: str = '') -> Pedido:
    pedido = obter(s, usuario, pedido_id)
    registro = pedido.registro
    if pedido.situacao != 'aguardando_resposta':
        raise ErroDeNegocio('Este pedido já foi respondido.')
    vinculo = membros.vinculo_ativo(s, usuario)
    eu = vinculo.membro
    if eu.id not in (registro.vendedor_id, registro.comprador_id) or eu.id == pedido.proposto_por_membro_id:
        raise ErroDeNegocio('Quem responde é a outra parte.')
    if not vinculo.assina:
        raise ErroDeNegocio(f'Só quem assina por {eu.nome} responde ao pedido.')
    pedido.respondido_por_usuario_id = usuario.id
    pedido.respondido_em = _agora()
    if not aceitar:
        pedido.situacao = 'recusado'
        pedido.motivo_recusa = (motivo_recusa or '').strip() or None
        motivo = f'. Motivo: {pedido.motivo_recusa}' if pedido.motivo_recusa else ''
        _evento(s, usuario, registro, 'pedido_recusado', f'{usuario.nome} recusou o pedido {pedido.numero}{motivo}')
        avisos.pedido_respondido(s, pedido)
        return pedido

    # Revalida: o armazém ou quem assume podem ter mudado desde a proposta
    _, erros = _validar(s, registro, _dados_de(pedido), date.today())
    if erros:
        raise ErroDeNegocio('O pedido não vale mais: ' + ' '.join(erros))
    pedido.situacao = 'em_assinatura'
    partes = [(registro.vendedor, PapelNoRegistro.VENDEDOR), (registro.comprador, PapelNoRegistro.COMPRADOR)]
    if pedido.entra:
        partes.append((pedido.entra, PapelNoRegistro.COMPRADOR))
    assinaturas = [
        Assinatura(membro_id=m.id, usuario_id=v.usuario_id, papel=papel, nome_assinante=v.usuario.nome)
        for m, papel in partes
        for v in m.signatarios()
    ]
    agora = _agora()
    pedido.envelope = Envelope(
        versao=1, aberto_em=agora, expira_em=agora + timedelta(days=config().validade_links_adesao_dias),
        documentos=[_documento(pedido, [f'{m.nome} · {v.usuario.nome}' for m, _ in partes for v in m.signatarios()])],
        assinaturas=assinaturas,
    )  # fmt: skip
    _evento(s, usuario, registro, 'pedido_aceito',
            f'{usuario.nome} aceitou o pedido {pedido.numero}. Falta todos assinarem o '
            f'{"distrato" if pedido.tipo == "distrato" else "aditivo"}')  # fmt: skip
    avisos.pedido_respondido(s, pedido)
    return pedido


def _dados_de(p: Pedido) -> DadosPedido:
    d = p.dados
    return DadosPedido(
        tipo=p.tipo, entrega_mes=d.get('entrega_mes'), entrega_ano=d.get('entrega_ano'), regiao=d.get('regiao'),
        armazem=d.get('armazem'), sacas=d.get('sacas'), entra_membro_id=p.entra_membro_id,
        preco_referencia=Decimal(d['preco_referencia']) if 'preco_referencia' in d else None,
        quem_paga=d.get('quem_paga'),
    )  # fmt: skip


def cancelar(s: Session, usuario: Usuario, pedido_id: int) -> Pedido:
    pedido = obter(s, usuario, pedido_id)
    if pedido.situacao != 'aguardando_resposta':
        raise ErroDeNegocio('Só dá para cancelar enquanto a outra parte não respondeu.')
    if membros.do_usuario(s, usuario).id != pedido.proposto_por_membro_id:
        raise ErroDeNegocio('Só quem propôs cancela.')
    pedido.situacao = 'cancelado'
    pedido.concluido_em = _agora()
    _evento(s, usuario, pedido.registro, 'pedido_cancelado', f'{usuario.nome} cancelou o pedido {pedido.numero}')
    return pedido


def minha_assinatura(pedido: Pedido, membro_id: int, usuario_id: int) -> Assinatura | None:
    if pedido.envelope is None:
        return None
    return next(
        (a for a in pedido.envelope.pendentes() if a.membro_id == membro_id and a.usuario_id == usuario_id), None
    )


def assinar(s: Session, usuario: Usuario, pedido_id: int) -> Pedido:
    pedido = obter(s, usuario, pedido_id)
    if pedido.situacao != 'em_assinatura':
        raise ErroDeNegocio('Este pedido não está em assinatura.')
    eu = membros.do_usuario(s, usuario)
    assinatura = minha_assinatura(pedido, eu.id, usuario.id)
    if assinatura is None:
        raise ErroDeNegocio(f'Não há assinatura sua pendente neste pedido, por {eu.nome}.')
    assinatura.assinado_em = _agora()
    pela = f' pela {eu.nome}' if eu.tipo_pessoa == TipoPessoa.PJ else ''
    _evento(s, usuario, pedido.registro, 'pedido_assinatura',
            f'{usuario.nome} assinou o {"distrato" if pedido.tipo == "distrato" else "aditivo"} {pedido.numero}{pela} '
            '(assinatura simulada)')  # fmt: skip
    if not pedido.envelope.pendentes():
        _aplicar(s, pedido)
    return pedido


def _aplicar(s: Session, pedido: Pedido):
    registro = pedido.registro
    pedido.envelope.situacao = SituacaoEnvelope.CONCLUIDO
    pedido.envelope.encerrado_em = _agora()
    texto = resumo(pedido)
    d = pedido.dados
    if pedido.tipo in ('antecipacao', 'ajuste'):
        if 'entrega_mes' in d:
            registro.entrega_mes, registro.entrega_ano = d['entrega_mes'], d['entrega_ano']
        if 'armazem' in d:
            registro.armazem_credenciado = armazens.ativo_por_nome(s, d['regiao'], d['armazem'])
            registro.regiao, registro.armazem = d['regiao'], d['armazem']
        if 'sacas' in d:
            registro.sacas = d['sacas']
        _evento(s, None, registro, 'aditivo_assinado',
                f'Aditivo {pedido.numero} assinado por todos: {texto}.{" " + SEM_ADITAMENTO if registro.com_cpr else ""}')  # fmt: skip
    elif pedido.tipo == 'troca_partes':
        registro.comprador_id = pedido.entra_membro_id
        registro.comprador = pedido.entra
        _evento(s, None, registro, 'aditivo_assinado',
                f'Aditivo {pedido.numero} assinado por todos: {pedido.entra.nome} assume como comprador, no lugar de '
                f'{pedido.sai.nome}. {SEM_ADITAMENTO}')  # fmt: skip
    else:
        transicionar(s, registro, 'distratar', Quem.SISTEMA, autor=None,
                     descricao=f'Distrato {pedido.numero} assinado por todos: {texto}.'
                     f'{" Baixa da CPR pedida à B3" if registro.com_cpr else ""}')  # fmt: skip
    pedido.situacao = 'assinado'
    pedido.concluido_em = _agora()
    avisos.pedido_assinado(s, pedido)
