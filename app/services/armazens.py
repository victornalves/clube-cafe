"""Armazéns gerais credenciados: cadastro direto pelo backoffice (RN-125 a RN-127).

O registro escolhe a região e depois um armazém ativo dela. Suspender tira o armazém do formulário até reativar;
descredenciar é o fim do credenciamento (pode ser refeito, com nova data). Registros já assinados não mudam.
"""

from dataclasses import dataclass
from datetime import date

from sqlalchemy import func, select, true
from sqlalchemy.orm import Session

from app.domain.formatos import cnpj_valido, so_digitos
from app.domain.models import Armazem, Papel, Registro, SituacaoArmazem, Usuario
from app.services import eventos
from app.services.erros import ErroDeNegocio, NaoEncontrado, exigir_papel

S = SituacaoArmazem
LIMITE_NOME = 35  # local de entrega na B3

ROTULO = {S.ATIVO: 'Ativo', S.SUSPENSO: 'Suspenso', S.DESCREDENCIADO: 'Descredenciado'}


@dataclass
class DadosArmazem:
    nome: str
    razao_social: str
    cnpj: str
    regiao: str
    cidade: str
    uf: str
    capacidade_sacas: int | None = None
    observacao: str | None = None
    credenciado_em: date | None = None


def _validar(s: Session, dados: DadosArmazem, armazem_id: int | None = None) -> list[str]:
    erros = []
    nome = (dados.nome or '').strip()
    if not nome:
        erros.append('Informe o nome do armazém.')
    elif len(nome) > LIMITE_NOME:
        erros.append(f'O nome vai na CPR e na B3 como local de entrega: até {LIMITE_NOME} caracteres.')
    for campo, rotulo in [('razao_social', 'a razão social'), ('regiao', 'a região'), ('cidade', 'o município')]:
        if not (getattr(dados, campo) or '').strip():
            erros.append(f'Informe {rotulo}.')
    if len((dados.uf or '').strip()) != 2:
        erros.append('UF precisa ter 2 letras.')
    cnpj = so_digitos(dados.cnpj)
    if not cnpj_valido(cnpj):
        erros.append('CNPJ inválido.')
    if dados.capacidade_sacas is not None and dados.capacidade_sacas < 0:
        erros.append('A capacidade não pode ser negativa.')
    outro = Armazem.id != armazem_id if armazem_id else true()
    if nome and s.scalar(select(Armazem).where(func.lower(Armazem.nome) == nome.lower(), outro)):
        erros.append('Já existe armazém com este nome.')
    if cnpj and (mesmo := s.scalar(select(Armazem).where(Armazem.cnpj == cnpj, outro))):
        erros.append(f'Já existe armazém com este CNPJ: {mesmo.nome}.')
    return erros


def _aplicar(a: Armazem, dados: DadosArmazem):
    a.nome = dados.nome.strip()
    a.razao_social = dados.razao_social.strip()
    a.cnpj = so_digitos(dados.cnpj)
    a.regiao = dados.regiao.strip()
    a.cidade = dados.cidade.strip()
    a.uf = dados.uf.strip().upper()
    a.capacidade_sacas = dados.capacidade_sacas
    a.observacao = (dados.observacao or '').strip() or None
    if dados.credenciado_em:
        a.credenciado_em = dados.credenciado_em


def _evento(s: Session, operador: Usuario, a: Armazem, tipo: str, descricao: str, **dados):
    eventos.registrar(
        s, autor=operador, tipo=tipo, entidade='armazem', entidade_id=a.id, descricao=descricao, dados=dados
    )


# Backoffice


def listar(s: Session, operador: Usuario) -> list[Armazem]:
    exigir_papel(operador, Papel.OPERADOR)
    return list(s.scalars(select(Armazem).order_by(Armazem.regiao, Armazem.nome)))


def obter(s: Session, operador: Usuario, armazem_id: int) -> Armazem:
    exigir_papel(operador, Papel.OPERADOR)
    armazem = s.get(Armazem, armazem_id)
    if armazem is None:
        raise NaoEncontrado
    return armazem


def regioes(s: Session) -> list[str]:
    """Todas as regiões já usadas, para o backoffice escolher (ou digitar uma nova)."""
    return list(s.scalars(select(Armazem.regiao).distinct().order_by(Armazem.regiao)))


def credenciar(s: Session, operador: Usuario, dados: DadosArmazem) -> Armazem:
    exigir_papel(operador, Papel.OPERADOR)
    if erros := _validar(s, dados):
        raise ErroDeNegocio(' '.join(erros))
    armazem = Armazem(situacao=S.ATIVO, credenciado_em=dados.credenciado_em or date.today())
    _aplicar(armazem, dados)
    s.add(armazem)
    s.flush()
    _evento(s, operador, armazem, 'armazem_credenciado', f'{operador.nome} credenciou o armazém {armazem.nome}')
    return armazem


def editar(s: Session, operador: Usuario, armazem_id: int, dados: DadosArmazem) -> Armazem:
    armazem = obter(s, operador, armazem_id)
    if erros := _validar(s, dados, armazem_id):
        raise ErroDeNegocio(' '.join(erros))
    antes = armazem.nome
    _aplicar(armazem, dados)
    renomeado = f' (era {antes})' if antes != armazem.nome else ''
    _evento(s, operador, armazem, 'armazem_editado', f'{operador.nome} alterou o cadastro{renomeado}')
    return armazem


def _mudar(s: Session, operador: Usuario, armazem_id: int, de: set[S], para: S, motivo: str, verbo: str) -> Armazem:
    armazem = obter(s, operador, armazem_id)
    if armazem.situacao not in de:
        raise ErroDeNegocio(f'Não dá para {verbo} um armazém {ROTULO[armazem.situacao].lower()}.')
    motivo = (motivo or '').strip()
    if para != S.ATIVO and not motivo:
        raise ErroDeNegocio('Informe o motivo.')
    anterior = armazem.situacao
    armazem.situacao = para
    armazem.motivo_situacao = motivo or None
    if anterior == S.DESCREDENCIADO:
        armazem.credenciado_em = date.today()  # credenciamento novo
    texto = f'{operador.nome}: {verbo} o armazém' + (f'. Motivo: {motivo}' if motivo else '')
    _evento(s, operador, armazem, f'armazem_{para.value}', texto, de=anterior.value, para=para.value)
    return armazem


def suspender(s: Session, operador: Usuario, armazem_id: int, motivo: str) -> Armazem:
    return _mudar(s, operador, armazem_id, {S.ATIVO}, S.SUSPENSO, motivo, 'suspender')


def reativar(s: Session, operador: Usuario, armazem_id: int) -> Armazem:
    return _mudar(s, operador, armazem_id, {S.SUSPENSO, S.DESCREDENCIADO}, S.ATIVO, '', 'reativar')


def descredenciar(s: Session, operador: Usuario, armazem_id: int, motivo: str) -> Armazem:
    return _mudar(s, operador, armazem_id, {S.ATIVO, S.SUSPENSO}, S.DESCREDENCIADO, motivo, 'descredenciar')


def entregas_por_armazem(s: Session, operador: Usuario) -> dict[int, int]:
    """Quantos registros escolheram cada armazém (a lista mostra o peso de cada um)."""
    exigir_papel(operador, Papel.OPERADOR)
    linhas = s.execute(
        select(Registro.armazem_id, func.count()).where(Registro.armazem_id.is_not(None)).group_by(Registro.armazem_id)
    )
    return {armazem_id: n for armazem_id, n in linhas}


def registros_com_entrega(s: Session, operador: Usuario, armazem_id: int) -> list[Registro]:
    """Os registros que entregam neste armazém, para o backoffice ver o impacto antes de suspender."""
    exigir_papel(operador, Papel.OPERADOR)
    return list(
        s.scalars(select(Registro).where(Registro.armazem_id == armazem_id).order_by(Registro.atualizado_em.desc()))
    )


# Formulário do registro


def ativos_por_regiao(s: Session) -> dict[str, list[str]]:
    """Região → nomes dos armazéns ativos dela. Região sem armazém ativo não aparece."""
    por_regiao: dict[str, list[str]] = {}
    for a in s.scalars(select(Armazem).where(Armazem.situacao == S.ATIVO).order_by(Armazem.regiao, Armazem.nome)):
        por_regiao.setdefault(a.regiao, []).append(a.nome)
    return por_regiao


def ativo_por_nome(s: Session, regiao: str | None, nome: str | None) -> Armazem | None:
    if not regiao or not nome:
        return None
    return s.scalar(select(Armazem).where(Armazem.regiao == regiao, Armazem.nome == nome, Armazem.situacao == S.ATIVO))
