"""Cadastro de membros e das pessoas que agem por eles.

A pessoa (Usuario) existe uma vez só, pelo CPF, e pode agir por vários membros: o titular de uma PF, ou sócio,
diretor, procurador ou funcionário de uma ou mais empresas. Quem assina pela empresa assina todo envelope dela
(assinatura conjunta) e os termos do Clube; quem não assina só opera. O perfil (administrador ou usuário) é outra
coisa: o administrador vê as pessoas da empresa e pede inclusão e saída ao backoffice.

Habilitações (pode vender, emite CPR) só o backoffice liga e desliga, e cada mudança vai para a auditoria.
"""

import secrets
import unicodedata
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.config import config
from app.domain.formatos import cnpj_valido, cpf_valido, email_valido, so_digitos
from app.domain.models import Atuacao, Membro, Papel, PerfilVinculo, TipoEmail, TipoPessoa, Usuario, Vinculo
from app.services import emails, eventos
from app.services.erros import ErroDeNegocio, NaoEncontrado, exigir_papel

TITULAR = 'Titular'


@dataclass
class DadosPessoa:
    nome: str
    cpf: str
    email: str
    funcao: str
    assina: bool = True
    perfil: PerfilVinculo = PerfilVinculo.USUARIO


@dataclass
class DadosMembro:
    tipo_pessoa: TipoPessoa
    documento: str
    nome: str  # nome ou razão social
    cidade: str
    uf: str
    propriedade: str | None = None
    matricula_imovel: str | None = None
    atuacoes: list[str] = field(default_factory=list)
    pode_vender: bool = False
    emite_cpr: bool = False
    # Na PF, o titular (CPF igual ao do membro) entra aqui também, e é o único que assina
    pessoas: list[DadosPessoa] = field(default_factory=list)


def _agora() -> datetime:
    return datetime.now(UTC)


def _com_vinculos():
    return selectinload(Membro.vinculos).selectinload(Vinculo.usuario)


def _validar(s: Session, dados: DadosMembro, membro_id: int | None = None) -> list[str]:
    erros = []
    documento = so_digitos(dados.documento)
    pj = dados.tipo_pessoa == TipoPessoa.PJ
    if not pj and not cpf_valido(documento):
        erros.append('CPF inválido.')
    if pj and not cnpj_valido(documento):
        erros.append('CNPJ inválido.')
    for campo, rotulo in [('nome', 'o nome ou a razão social'), ('cidade', 'a cidade')]:
        if not (getattr(dados, campo) or '').strip():
            erros.append(f'Informe {rotulo}.')
    if len((dados.uf or '').strip()) != 2:
        erros.append('UF precisa ter 2 letras.')
    mesmo_documento = s.scalar(select(Membro).where(Membro.documento == documento, Membro.id != membro_id))
    if mesmo_documento:
        erros.append(f'Já existe membro com este documento: {mesmo_documento.nome}.')

    cpfs, emails_vistos = set(), set()
    for i, p in enumerate(dados.pessoas, start=1):
        rotulo = (p.nome or '').strip() or f'Pessoa {i}'
        cpf, email = so_digitos(p.cpf), (p.email or '').strip().lower()
        if not (p.nome or '').strip():
            erros.append(f'Pessoa {i}: informe o nome.')
        if not cpf_valido(cpf):
            erros.append(f'{rotulo}: CPF inválido.')
        elif cpf in cpfs:
            erros.append(f'{rotulo}: o CPF aparece duas vezes.')
        if not email_valido(email):
            erros.append(f'{rotulo}: e-mail inválido.')
        elif email in emails_vistos:
            erros.append(f'{rotulo}: o e-mail aparece duas vezes.')
        if not (p.funcao or '').strip():
            erros.append(f'{rotulo}: informe a função.')
        cpfs.add(cpf)
        emails_vistos.add(email)
        erros += _conflito_de_pessoa(s, cpf, email, rotulo)

    signatarios = [p for p in dados.pessoas if p.assina]
    if not signatarios:
        erros.append('Indique pelo menos uma pessoa que assina pelo membro.')
    if not pj and [so_digitos(p.cpf) for p in signatarios] != [documento]:
        erros.append('Na pessoa física, só o titular assina, com o próprio CPF.')
    erros += erros_de_habilitacao(dados)
    return erros


def erros_de_habilitacao(dados: DadosMembro) -> list[str]:
    erros = []
    if not dados.atuacoes:
        erros.append('Marque pelo menos uma atuação.')
    if any(a not in set(Atuacao) for a in dados.atuacoes):
        erros.append('Atuação desconhecida.')
    if dados.emite_cpr:
        if not dados.pode_vender:
            erros.append('Para emitir CPR, o membro precisa poder vender.')
        if not {'produtor', 'cooperativa'} & set(dados.atuacoes):
            erros.append('Só produtor ou cooperativa emite CPR.')
        if not (dados.propriedade or '').strip() or not (dados.matricula_imovel or '').strip():
            erros.append('Para emitir CPR, informe o imóvel de produção e a matrícula: a CPR exige os dois.')
    return erros


def _conflito_de_pessoa(s: Session, cpf: str, email: str, rotulo: str) -> list[str]:
    """A mesma pessoa é reaproveitada pelo CPF; o e-mail precisa bater com o que ela já tem."""
    por_cpf = s.scalar(select(Usuario).where(Usuario.cpf == cpf)) if cpf else None
    por_email = s.scalar(select(Usuario).where(Usuario.email == email)) if email else None
    if por_cpf and por_cpf.papel != Papel.MEMBRO or por_email and por_email.papel != Papel.MEMBRO:
        return [f'{rotulo}: este CPF ou e-mail é de uma conta do backoffice.']
    if por_cpf and por_cpf.email != email:
        return [f'{rotulo}: este CPF já está cadastrado com o e-mail {por_cpf.email}.']
    if por_email and por_email.cpf != cpf:
        return [f'{rotulo}: este e-mail já é de outra pessoa ({por_email.nome}).']
    return []


def _pessoa(s: Session, dados: DadosPessoa, membro: Membro) -> Usuario:
    """Pessoa existente (pelo CPF) ganha o vínculo; pessoa nova nasce sem senha e recebe o link de primeiro acesso."""
    cpf = so_digitos(dados.cpf)
    usuario = s.scalar(select(Usuario).where(Usuario.cpf == cpf))
    if usuario:
        emails.enviar(
            s, TipoEmail.CADASTRO_VINCULO, para_nome=usuario.nome, para_email=usuario.email,
            assunto=f'Você agora age por {membro.nome}',
            corpo=f'O backoffice do Clube vinculou você a {membro.nome}, como {dados.funcao.strip().lower()}. '
            'Entre com a sua conta de sempre e escolha, no seu nome no topo da tela, por quem está operando.',
            link='/login', rotulo_link='Entrar',
        )  # fmt: skip
        return usuario
    usuario = Usuario(
        email=dados.email.strip().lower(),
        nome=dados.nome.strip(),
        cpf=cpf,
        senha_hash=None,
        papel=Papel.MEMBRO,
        convite_token=secrets.token_urlsafe(24),
        convite_expira_em=_agora() + timedelta(days=config().validade_links_adesao_dias),
    )
    s.add(usuario)
    s.flush()
    emails.enviar(
        s, TipoEmail.CADASTRO_CONVITE, para_nome=usuario.nome, para_email=usuario.email,
        assunto='Crie sua senha na Clube do Café',
        corpo=f'O backoffice do Clube cadastrou você para agir por {membro.nome}, como '
        f'{dados.funcao.strip().lower()}. Crie a sua senha pelo link abaixo.',
        link=f'/acesso/{usuario.convite_token}', rotulo_link='Criar minha senha',
    )  # fmt: skip
    return usuario


def _aplicar(s: Session, membro: Membro, dados: DadosMembro):
    membro.tipo_pessoa = dados.tipo_pessoa
    membro.documento = so_digitos(dados.documento)
    membro.nome = dados.nome.strip()
    membro.cidade = dados.cidade.strip()
    membro.uf = dados.uf.strip().upper()
    membro.propriedade = (dados.propriedade or '').strip() or None
    membro.matricula_imovel = (dados.matricula_imovel or '').strip() or None
    membro.atuacoes = [a for a in Atuacao if a in dados.atuacoes]
    membro.pode_vender = dados.pode_vender
    membro.emite_cpr = dados.emite_cpr

    # Vínculos: casados pelo CPF. Quem saiu da lista perde o vínculo; quem passa a assinar assina os termos de novo.
    atuais = {v.usuario.cpf: v for v in membro.vinculos}
    novos = {so_digitos(p.cpf): p for p in dados.pessoas}
    for cpf, vinculo in atuais.items():
        if cpf not in novos:
            membro.vinculos.remove(vinculo)
    for cpf, p in novos.items():
        vinculo = atuais.get(cpf)
        if vinculo is None:
            vinculo = Vinculo(usuario=_pessoa(s, p, membro), funcao=p.funcao.strip(), assina=p.assina)
            membro.vinculos.append(vinculo)
        elif p.assina and not vinculo.assina:
            vinculo.termos_aceitos_em = None
            vinculo.termos_versao = None
        vinculo.funcao = p.funcao.strip()
        vinculo.assina = p.assina
        # Na pessoa física, o titular administra a própria conta
        vinculo.perfil = PerfilVinculo.ADMINISTRADOR if membro.tipo_pessoa == TipoPessoa.PF else p.perfil
    # Toda empresa tem ao menos um administrador: sem indicação, é o primeiro que assina
    if membro.vinculos and not any(v.perfil == PerfilVinculo.ADMINISTRADOR for v in membro.vinculos):
        primeiro = next((v for v in membro.vinculos if v.assina), membro.vinculos[0])
        primeiro.perfil = PerfilVinculo.ADMINISTRADOR


HABILITACOES = {'pode_vender': 'pode vender', 'emite_cpr': 'emite CPR'}


def _habilitacoes(membro: Membro) -> dict[str, bool]:
    return {campo: getattr(membro, campo) for campo in HABILITACOES}


def _registrar_habilitacoes(s: Session, operador: Usuario, membro: Membro, antes: dict[str, bool]):
    """Uma linha na auditoria para cada habilitação que mudou (decisão de 15/12/2026)."""
    for campo, rotulo in HABILITACOES.items():
        agora = getattr(membro, campo)
        if antes.get(campo, False) == agora:
            continue
        eventos.registrar(
            s, autor=operador, tipo='habilitacao_alterada', entidade='membro', entidade_id=membro.id,
            descricao=f'{membro.nome}: {"habilitado" if agora else "desabilitado"} — {rotulo}',
            dados={'habilitacao': campo, 'de': antes.get(campo, False), 'para': agora},
        )  # fmt: skip


def listar(s: Session, operador: Usuario) -> list[Membro]:
    exigir_papel(operador, Papel.OPERADOR)
    return list(s.scalars(select(Membro).options(_com_vinculos()).order_by(Membro.nome)))


def obter(s: Session, operador: Usuario, membro_id: int) -> Membro:
    exigir_papel(operador, Papel.OPERADOR)
    membro = s.scalar(select(Membro).options(_com_vinculos()).where(Membro.id == membro_id))
    if membro is None:
        raise NaoEncontrado
    return membro


def outras_empresas(s: Session, operador: Usuario, membro: Membro) -> dict[int, list[str]]:
    """Pessoa → outros membros por quem ela também age (a mesma pessoa em várias empresas)."""
    exigir_papel(operador, Papel.OPERADOR)
    ids = [v.usuario_id for v in membro.vinculos]
    if not ids:
        return {}
    linhas = s.execute(
        select(Vinculo.usuario_id, Membro.nome)
        .join(Membro, Membro.id == Vinculo.membro_id)
        .where(Vinculo.usuario_id.in_(ids), Vinculo.membro_id != membro.id)
        .order_by(Membro.nome)
    )
    outras: dict[int, list[str]] = {}
    for usuario_id, nome in linhas:
        outras.setdefault(usuario_id, []).append(nome)
    return outras


def criar(s: Session, operador: Usuario, dados: DadosMembro) -> Membro:
    exigir_papel(operador, Papel.OPERADOR)
    if erros := _validar(s, dados):
        raise ErroDeNegocio(' '.join(erros))
    membro = Membro(vinculos=[])
    s.add(membro)
    _aplicar(s, membro, dados)
    s.flush()
    eventos.registrar(
        s, autor=operador, tipo='membro_criado', entidade='membro', entidade_id=membro.id, descricao='Membro cadastrado'
    )
    _registrar_habilitacoes(s, operador, membro, {})
    return membro


def editar(s: Session, operador: Usuario, membro_id: int, dados: DadosMembro) -> Membro:
    membro = obter(s, operador, membro_id)
    if erros := _validar(s, dados, membro_id):
        raise ErroDeNegocio(' '.join(erros))
    antes = _habilitacoes(membro)
    _aplicar(s, membro, dados)
    s.flush()
    eventos.registrar(
        s, autor=operador, tipo='membro_editado', entidade='membro', entidade_id=membro.id,
        descricao='Cadastro alterado', dados={'pessoas': [v.usuario.nome for v in membro.vinculos]},
    )  # fmt: skip
    _registrar_habilitacoes(s, operador, membro, antes)
    return membro


def alterar_ativo(s: Session, operador: Usuario, membro_id: int, ativo: bool) -> Membro:
    membro = obter(s, operador, membro_id)
    membro.ativo = ativo
    eventos.registrar(
        s, autor=operador, tipo='membro_ativado' if ativo else 'membro_desativado', entidade='membro',
        entidade_id=membro.id, descricao='Membro reativado' if ativo else 'Membro desativado',
    )  # fmt: skip
    return membro


def selecionaveis(s: Session) -> list[Membro]:
    """Quem pode ser parte de um registro: ativo, e todos os que assinam por ele aceitaram os termos."""
    return [m for m in s.scalars(select(Membro).options(_com_vinculos()).order_by(Membro.nome)) if m.apto()]


MINIMO_BUSCA = 3
LIMITE_BUSCA = 10


def buscar(s: Session, termo: str) -> list[Membro]:
    """A outra parte de um registro, pelo nome (ao menos 3 letras) ou pelo CPF/CNPJ exato. Sem lista de todos os
    membros: só aparece quem bate com o que foi digitado (reunião 5). Os termos de privacidade autorizam a consulta
    de quem é membro. Só devolve quem pode ser parte agora."""
    termo = (termo or '').strip()
    digitos = so_digitos(termo)
    if len(digitos) in (11, 14) and not any(c.isalpha() for c in termo):
        filtro = Membro.documento == digitos
    elif len(termo) >= MINIMO_BUSCA:
        # Sem acento e sem caixa, em Python: o Clube tem poucos membros e o Postgres não tem unaccent instalado
        procura = _sem_acento(termo)
        consulta = select(Membro).options(_com_vinculos()).where(Membro.ativo).order_by(Membro.nome)
        return [m for m in s.scalars(consulta) if procura in _sem_acento(m.nome) and m.apto()][:LIMITE_BUSCA]
    else:
        return []
    achados = s.scalars(select(Membro).options(_com_vinculos()).where(filtro, Membro.ativo))
    return [m for m in achados if m.apto()]


def _sem_acento(texto: str) -> str:
    return ''.join(c for c in unicodedata.normalize('NFD', texto.lower()) if unicodedata.category(c) != 'Mn')


def vinculos_do_usuario(s: Session, usuario: Usuario) -> list[Vinculo]:
    """Os membros (ativos) por quem a pessoa pode operar, na ordem em que foram vinculados."""
    exigir_papel(usuario, Papel.MEMBRO)
    return list(
        s.scalars(
            select(Vinculo)
            .join(Vinculo.membro)
            .options(selectinload(Vinculo.membro))
            .where(Vinculo.usuario_id == usuario.id, Membro.ativo)
            .order_by(Vinculo.id)
        )
    )


def vinculo_ativo(s: Session, usuario: Usuario) -> Vinculo:
    """O vínculo em nome de quem a pessoa opera agora: o escolhido na sessão, se ainda vale, ou o primeiro."""
    vinculos = vinculos_do_usuario(s, usuario)
    if not vinculos:
        raise NaoEncontrado
    return next((v for v in vinculos if v.membro_id == usuario.membro_ativo_id), vinculos[0])


def do_usuario(s: Session, usuario: Usuario) -> Membro:
    """O membro em nome de quem a pessoa está operando. Toda regra de acesso do membro parte daqui."""
    return vinculo_ativo(s, usuario).membro
