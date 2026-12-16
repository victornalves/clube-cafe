"""Casos de uso do registro. Toda função recebe o usuário e filtra na origem (arquitetura-seguranca.md, controle 1)."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy import Select, or_, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.domain import estados
from app.domain.catalogos import MODALIDADES, MODALIDADES_REGISTRAVEIS, PRODUTO_PADRAO, ULTIMO_ANO_ENTREGA
from app.domain.estados import Estado, Quem
from app.domain.models import (
    AceiteRegistro,
    Assinatura,
    Envelope,
    Membro,
    ModalidadeLiquidacao,
    Ocorrencia,
    Papel,
    PapelNoRegistro,
    Pedido,
    Registro,
    SituacaoArmazem,
    Usuario,
    ViaRegistro,
    Vinculo,
)
from app.services import armazens, eventos, membros, parametros
from app.services.erros import ErroDeNegocio, NaoEncontrado


@dataclass
class DadosPartes:
    papel_autor: PapelNoRegistro
    vendedor_id: int | None
    comprador_id: int | None
    corretor_vendedor_id: int | None = None
    corretor_comprador_id: int | None = None  # o mesmo do vendedor quando um corretor atende os dois lados


@dataclass
class DadosObjeto:
    sacas: int | None
    preco_saca: Decimal | None
    regiao: str | None
    armazem: str | None
    entrega_mes: int | None
    entrega_ano: int | None
    adiantamento: str = 'nao'  # nao | total | parcial (reunião 5)
    valor_adiantado: Decimal | None = None  # só no parcial; no total, é o valor do contrato
    modalidade: ModalidadeLiquidacao = ModalidadeLiquidacao.FISICA
    com_cpr: bool = False  # só vale se o vendedor emite CPR (15/12/2026)
    produto: str = PRODUTO_PADRAO  # sempre arábica, fora da tela (15/12/2026)


def _visiveis(s: Session, usuario: Usuario) -> Select:
    # Tudo o que as telas leem depois que a sessão fecha: partes com quem assina, e cada assinatura com a pessoa
    consulta = select(Registro).options(
        *(
            joinedload(parte).selectinload(Membro.vinculos).selectinload(Vinculo.usuario)
            for parte in (
                Registro.vendedor,
                Registro.comprador,
                Registro.corretor_vendedor,
                Registro.corretor_comprador,
            )
        ),
        joinedload(Registro.autor),
        joinedload(Registro.armazem_credenciado),
        selectinload(Registro.envelopes).selectinload(Envelope.assinaturas).selectinload(Assinatura.usuario),
        selectinload(Registro.envelopes).selectinload(Envelope.assinaturas).selectinload(Assinatura.membro),
        selectinload(Registro.envelopes).selectinload(Envelope.documentos),
        selectinload(Registro.pagamentos),
        selectinload(Registro.aceites).selectinload(AceiteRegistro.usuario),
        selectinload(Registro.comprovantes),
        selectinload(Registro.ocorrencias).selectinload(Ocorrencia.aberta_por),
        *(
            selectinload(Registro.pedidos).selectinload(rel)
            for rel in (
                Pedido.proposto_por,
                Pedido.proposto_por_usuario,
                Pedido.entra,
                Pedido.sai,
                Pedido.respondido_por,
            )
        ),
        selectinload(Registro.pedidos)
        .selectinload(Pedido.envelope)
        .selectinload(Envelope.assinaturas)
        .selectinload(Assinatura.usuario),
        selectinload(Registro.pedidos)
        .selectinload(Pedido.envelope)
        .selectinload(Envelope.assinaturas)
        .selectinload(Assinatura.membro),
        selectinload(Registro.pedidos).selectinload(Pedido.envelope).selectinload(Envelope.documentos),
    )
    if usuario.papel == Papel.OPERADOR:
        return consulta
    # Membro: vê os registros do membro em nome de quem está operando. O rascunho, só quem o criou;
    # as outras partes (e os colegas da mesma empresa), depois que o envelope chegou até elas.
    membro_id = membros.do_usuario(s, usuario).id
    # Troca de partes: quem entra vê o registro desde a assinatura do aditivo; quem saiu continua vendo o histórico
    na_troca = Registro.id.in_(
        select(Pedido.registro_id).where(
            or_(Pedido.entra_membro_id == membro_id, Pedido.sai_membro_id == membro_id),
            Pedido.situacao.in_(['em_assinatura', 'assinado']),
        )
    )
    e_parte = or_(
        Registro.vendedor_id == membro_id,
        Registro.comprador_id == membro_id,
        Registro.corretor_vendedor_id == membro_id,
        Registro.corretor_comprador_id == membro_id,
        na_troca,
    )
    return consulta.where(e_parte, or_(Registro.autor_id == usuario.id, Registro.enviado_as_partes_em.is_not(None)))


def listar(s: Session, usuario: Usuario) -> list[Registro]:
    return list(s.scalars(_visiveis(s, usuario).order_by(Registro.atualizado_em.desc())).unique())


def obter(s: Session, usuario: Usuario, registro_id: int) -> Registro:
    registro = s.scalars(_visiveis(s, usuario).where(Registro.id == registro_id)).unique().one_or_none()
    if registro is None:
        raise NaoEncontrado
    return registro


def rascunho_do_autor(s: Session, usuario: Usuario, registro_id: int) -> Registro:
    registro = obter(s, usuario, registro_id)
    if registro.autor_id != usuario.id:
        raise NaoEncontrado
    if registro.estado != Estado.RASCUNHO:
        raise ErroDeNegocio('Só é possível alterar um registro em rascunho.')
    return registro


def _validar_partes(s: Session, usuario: Usuario, dados: DadosPartes) -> list[str]:
    eu = membros.do_usuario(s, usuario)
    erros = []
    corretores = {i for i in (dados.corretor_vendedor_id, dados.corretor_comprador_id) if i}
    esperado = {
        PapelNoRegistro.VENDEDOR: {dados.vendedor_id},
        PapelNoRegistro.COMPRADOR: {dados.comprador_id},
        PapelNoRegistro.CORRETOR: corretores,
    }[dados.papel_autor]
    if eu.id not in esperado:
        erros.append('Você precisa ocupar o papel que escolheu.')
    if dados.papel_autor == PapelNoRegistro.CORRETOR and not eu.corretor:
        erros.append('Seu cadastro não é de corretor.')
    if not dados.vendedor_id:
        erros.append('Informe o vendedor.')
    if not dados.comprador_id:
        erros.append('Informe o comprador.')
    # Um corretor pode atender os dois lados, mas não ser vendedor ou comprador do mesmo contrato
    ids = [i for i in (dados.vendedor_id, dados.comprador_id, *corretores) if i]
    if len(ids) != len(set(ids)):
        erros.append('A mesma pessoa não pode ocupar dois papéis.')

    selecionaveis = {m.id: m for m in membros.selecionaveis(s)}
    for i in ids:
        if i not in selecionaveis:
            erros.append(
                'Todas as partes precisam ser membros ativos, com os termos do Clube aceitos por todos '
                'os que assinam por elas.'
            )
            break
    if any(i in selecionaveis and not selecionaveis[i].corretor for i in corretores):
        erros.append('O intermediário escolhido não é corretor.')
    vendedor = selecionaveis.get(dados.vendedor_id)
    if vendedor is not None and not vendedor.pode_vender:
        erros.append(f'{vendedor.nome} não está habilitado a vender no Clube.')
    return erros


def pode_ter_cpr(registro: Registro) -> bool:
    """O bloco "Emitir CPR" só aparece quando o vendedor é habilitado pelo backoffice (15/12/2026)."""
    return bool(registro.vendedor and registro.vendedor.emite_cpr)


def criar_rascunho(s: Session, usuario: Usuario, dados: DadosPartes) -> Registro:
    if erros := _validar_partes(s, usuario, dados):
        raise ErroDeNegocio(' '.join(erros))
    registro = Registro(
        autor_id=usuario.id,
        papel_autor=dados.papel_autor,
        vendedor_id=dados.vendedor_id,
        comprador_id=dados.comprador_id,
        corretor_vendedor_id=dados.corretor_vendedor_id,
        corretor_comprador_id=dados.corretor_comprador_id,
    )
    s.add(registro)
    s.flush()
    registro.numero = f'CRTC-{date.today().year}-{registro.id:04d}'
    eventos.registrar(
        s, autor=usuario, tipo='registro_criado', entidade='registro', entidade_id=registro.id,
        descricao=f'{usuario.nome} criou o registro',
    )  # fmt: skip
    return registro


def salvar_partes(s: Session, usuario: Usuario, registro_id: int, dados: DadosPartes) -> Registro:
    registro = rascunho_do_autor(s, usuario, registro_id)
    if erros := _validar_partes(s, usuario, dados):
        raise ErroDeNegocio(' '.join(erros))
    registro.papel_autor = dados.papel_autor
    registro.vendedor_id = dados.vendedor_id
    registro.comprador_id = dados.comprador_id
    registro.corretor_vendedor_id = dados.corretor_vendedor_id
    registro.corretor_comprador_id = dados.corretor_comprador_id
    s.flush()
    s.expire(registro, ['vendedor'])
    if not pode_ter_cpr(registro):
        registro.via = ViaRegistro.CLUBE  # o novo vendedor não emite CPR
    eventos.registrar(
        s, autor=usuario, tipo='partes_alteradas', entidade='registro', entidade_id=registro.id,
        descricao='Partes alteradas',
    )  # fmt: skip
    return registro


def salvar_objeto(s: Session, usuario: Usuario, registro_id: int, dados: DadosObjeto) -> Registro:
    """Grava mesmo incompleto: o rascunho é salvo a cada etapa (conexão fraca no campo)."""
    registro = rascunho_do_autor(s, usuario, registro_id)
    if not parametros.pagamento_adiantado(s):
        dados.adiantamento, dados.valor_adiantado = 'nao', None  # escondido por ora (15/12/2026)
    for campo, valor in vars(dados).items():
        if campo not in ('adiantamento', 'com_cpr'):
            setattr(registro, campo, valor)
    registro.produto = PRODUTO_PADRAO
    registro.via = ViaRegistro.B3 if dados.com_cpr and pode_ter_cpr(registro) else ViaRegistro.CLUBE
    registro.pagamento_adiantado = dados.adiantamento in ('total', 'parcial')
    if dados.adiantamento == 'total':
        registro.valor_adiantado = registro.valor_total
    elif dados.adiantamento != 'parcial':
        registro.valor_adiantado = None
    if registro.modalidade != ModalidadeLiquidacao.FISICA:
        registro.regiao = registro.armazem = None  # RN-124: sem entrega física, sem armazém
    # Região e nome ficam como cópia; o vínculo com o cadastro só vale para armazém ativo daquela região
    registro.armazem_credenciado = armazens.ativo_por_nome(s, registro.regiao, registro.armazem)
    eventos.registrar(
        s, autor=usuario, tipo='objeto_alterado', entidade='registro', entidade_id=registro.id,
        descricao='Objeto, preço e entrega alterados',
    )  # fmt: skip
    return registro


def pendencias_objeto(registro: Registro, hoje: date | None = None) -> list[str]:
    """O que falta para o rascunho seguir para a revisão."""
    hoje = hoje or date.today()
    erros = []
    if not registro.sacas or registro.sacas <= 0:
        erros.append('Informe a quantidade de sacas.')
    if not registro.preco_saca or registro.preco_saca <= 0:
        erros.append('Informe o preço por saca.')
    armazem = registro.armazem_credenciado
    if registro.modalidade != ModalidadeLiquidacao.FISICA:
        pass  # RN-124: armazém só na modalidade física
    elif not registro.regiao:
        erros.append('Escolha a região.')
    elif armazem is None or armazem.regiao != registro.regiao or armazem.nome != registro.armazem:
        erros.append('Escolha o armazém de entrega.')
    elif armazem.situacao != SituacaoArmazem.ATIVO:
        erros.append(f'O armazém {armazem.nome} está {armazem.situacao.value} no Clube. Escolha outro.')
    if registro.pagamento_adiantado and registro.valor_total:
        if not registro.valor_adiantado or registro.valor_adiantado <= 0:
            erros.append('Informe o valor adiantado.')
        elif registro.valor_adiantado > registro.valor_total:
            erros.append('O valor adiantado passa do valor total do contrato.')
    if not registro.entrega_mes or not registro.entrega_ano:
        erros.append('Informe o mês e o ano de entrega.')
    elif (registro.entrega_ano, registro.entrega_mes) < (hoje.year, hoje.month):
        erros.append('O mês de entrega já passou.')
    elif registro.com_cpr and registro.entrega_ano > ULTIMO_ANO_ENTREGA:
        # O prazo máximo é limite da CPR na B3; sem CPR, não se aplica (15/12/2026)
        erros.append(f'Com CPR, a entrega vai no máximo até dezembro de {ULTIMO_ANO_ENTREGA}.')
    if registro.com_cpr and not pode_ter_cpr(registro):
        erros.append(f'{registro.vendedor.nome} não está habilitado a emitir CPR. Registre pelo Clube.')
    return erros


def modalidade_pendente(registro: Registro) -> list[str]:
    """A modalidade ainda não registrável (só a física cabe na CPR física hoje, pendência 1.36)."""
    if registro.modalidade.value in MODALIDADES_REGISTRAVEIS:
        return []
    nome = MODALIDADES[registro.modalidade.value][0].lower()
    return [(f'A modalidade "{nome}" ainda não pode ser registrada: falta o escritório confirmar se ela cabe numa CPR '
            'física (pendência 1.36). O rascunho fica salvo; para registrar agora, use a modalidade física.')]  # fmt: skip


def transicionar(
    s: Session,
    registro: Registro,
    acao: str,
    quem: Quem,
    *,
    autor: Usuario | None,
    descricao: str,
    dados: dict | None = None,
) -> estados.Transicao:
    """Única porta de mudança de estado: valida na tabela e grava o evento."""
    origem = registro.estado
    t = estados.transicao(acao, origem, quem)
    registro.estado = t.destino
    eventos.registrar(
        s, autor=autor, tipo=acao, entidade='registro', entidade_id=registro.id, descricao=descricao,
        dados={'de': origem.value, 'para': t.destino.value, 'referencia': t.referencia, **(dados or {})},
    )  # fmt: skip
    return t


def descartar(s: Session, usuario: Usuario, registro_id: int) -> Registro:
    registro = rascunho_do_autor(s, usuario, registro_id)
    transicionar(s, registro, 'descartar', Quem.AUTOR, autor=usuario, descricao=f'{usuario.nome} descartou o rascunho')
    return registro
