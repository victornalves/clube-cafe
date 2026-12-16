"""Pedidos de acesso (G, decisão de 15/12/2026).

O administrador de um membro pede a inclusão de uma pessoa (ou a saída de alguém); o backoffice sempre decide.
Aprovada a inclusão, a pessoa recebe o link para criar a senha (ou, se já tem conta, o aviso do novo vínculo) e,
no primeiro acesso por este membro, aceita os termos do Clube, assinando ou não pelos contratos (RN-154).
"""

from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.domain.formatos import cpf_valido, email_valido, so_digitos
from app.domain.models import Membro, Papel, PedidoAcesso, PerfilVinculo, TipoEmail, Usuario, Vinculo
from app.services import emails, eventos, membros
from app.services.erros import AcessoNegado, ErroDeNegocio, NaoEncontrado, exigir_papel

PERFIS = {PerfilVinculo.ADMINISTRADOR: 'Administrador', PerfilVinculo.USUARIO: 'Usuário'}


@dataclass
class DadosInclusao:
    nome: str
    cpf: str
    email: str
    funcao: str
    assina: bool = False
    perfil: PerfilVinculo = PerfilVinculo.USUARIO
    observacao: str = ''


def _agora() -> datetime:
    return datetime.now(UTC)


def administra(s: Session, usuario: Usuario) -> Vinculo | None:
    """O vínculo ativo, se a pessoa é administradora do membro por quem opera agora."""
    vinculo = membros.vinculo_ativo(s, usuario)
    return vinculo if vinculo.perfil == PerfilVinculo.ADMINISTRADOR else None


def _exigir_admin(s: Session, usuario: Usuario) -> Vinculo:
    exigir_papel(usuario, Papel.MEMBRO)
    vinculo = administra(s, usuario)
    if vinculo is None:
        raise AcessoNegado('Só um administrador do membro pede inclusão ou saída de pessoas.')
    return vinculo


def _aguardando(s: Session, membro_id: int) -> list[PedidoAcesso]:
    return list(s.scalars(select(PedidoAcesso).where(PedidoAcesso.membro_id == membro_id,
                                                     PedidoAcesso.situacao == 'aguardando')))  # fmt: skip


def pedir_inclusao(s: Session, usuario: Usuario, dados: DadosInclusao) -> PedidoAcesso:
    vinculo = _exigir_admin(s, usuario)
    membro = vinculo.membro
    cpf, email = so_digitos(dados.cpf), (dados.email or '').strip().lower()
    erros = []
    if not (dados.nome or '').strip():
        erros.append('Informe o nome.')
    if not cpf_valido(cpf):
        erros.append('CPF inválido.')
    if not email_valido(email):
        erros.append('E-mail inválido.')
    if not (dados.funcao or '').strip():
        erros.append('Informe a função na empresa.')
    if not erros:
        erros += membros._conflito_de_pessoa(s, cpf, email, 'Pessoa')
    if any(v.usuario.cpf == cpf for v in membro.vinculos):
        erros.append('Esta pessoa já age por este membro.')
    if any(p.tipo == 'inclusao' and p.cpf == cpf for p in _aguardando(s, membro.id)):
        erros.append('Já existe um pedido aguardando o backoffice para esta pessoa.')
    if erros:
        raise ErroDeNegocio(' '.join(erros))
    pedido = PedidoAcesso(
        tipo='inclusao', membro_id=membro.id, pedido_por_id=usuario.id, criado_em=_agora(), nome=dados.nome.strip(),
        cpf=cpf, email=email, funcao=dados.funcao.strip(), assina=dados.assina, perfil=dados.perfil,
        observacao=(dados.observacao or '').strip() or None,
    )  # fmt: skip
    s.add(pedido)
    s.flush()
    eventos.registrar(s, autor=usuario, tipo='acesso_pedido', entidade='membro', entidade_id=membro.id,
                      descricao=f'{usuario.nome} pediu a inclusão de {pedido.nome} ({pedido.funcao}, '
                      f'{PERFIS[pedido.perfil].lower()}{", assina" if pedido.assina else ""}) em {membro.nome}')  # fmt: skip
    emails.enviar(s, TipoEmail.ACESSO_PEDIDO, para_nome=usuario.nome, para_email=usuario.email,
                  assunto=f'Pedido de inclusão de {pedido.nome} recebido',
                  corpo=f'Recebemos o seu pedido para incluir {pedido.nome} em {membro.nome}. O backoffice do Clube '
                  'analisa e avisa você da decisão.', link='/conta', rotulo_link='Ver em Minha conta')  # fmt: skip
    return pedido


def pedir_saida(s: Session, usuario: Usuario, vinculo_id: int, observacao: str = '') -> PedidoAcesso:
    meu = _exigir_admin(s, usuario)
    membro = meu.membro
    alvo = next((v for v in membro.vinculos if v.id == vinculo_id), None)
    if alvo is None:
        raise NaoEncontrado
    admins = [v for v in membro.vinculos if v.perfil == PerfilVinculo.ADMINISTRADOR]
    if alvo.perfil == PerfilVinculo.ADMINISTRADOR and len(admins) == 1:
        raise ErroDeNegocio('O membro precisa de ao menos um administrador. Peça a inclusão de outro antes.')
    if any(p.tipo == 'saida' and p.vinculo_id == vinculo_id for p in _aguardando(s, membro.id)):
        raise ErroDeNegocio('Já existe um pedido de saída aguardando o backoffice para esta pessoa.')
    pedido = PedidoAcesso(tipo='saida', membro_id=membro.id, pedido_por_id=usuario.id, criado_em=_agora(),
                          nome=alvo.usuario.nome, cpf=alvo.usuario.cpf, email=alvo.usuario.email, funcao=alvo.funcao,
                          assina=alvo.assina, perfil=alvo.perfil, vinculo_id=alvo.id,
                          observacao=(observacao or '').strip() or None)  # fmt: skip
    s.add(pedido)
    s.flush()
    eventos.registrar(s, autor=usuario, tipo='acesso_pedido', entidade='membro', entidade_id=membro.id,
                      descricao=f'{usuario.nome} pediu a saída de {pedido.nome} de {membro.nome}')  # fmt: skip
    return pedido


def do_membro(s: Session, usuario: Usuario) -> list[PedidoAcesso]:
    vinculo = _exigir_admin(s, usuario)
    return list(s.scalars(select(PedidoAcesso).options(selectinload(PedidoAcesso.pedido_por))
                          .where(PedidoAcesso.membro_id == vinculo.membro_id)
                          .order_by(PedidoAcesso.criado_em.desc())))  # fmt: skip


def listar(s: Session, operador: Usuario) -> list[PedidoAcesso]:
    exigir_papel(operador, Papel.OPERADOR)
    return list(s.scalars(
        select(PedidoAcesso).options(selectinload(PedidoAcesso.membro), selectinload(PedidoAcesso.pedido_por))
        .order_by((PedidoAcesso.situacao != 'aguardando'), PedidoAcesso.criado_em.desc())
    ))  # fmt: skip


def _pedido(s: Session, operador: Usuario, pedido_id: int) -> PedidoAcesso:
    exigir_papel(operador, Papel.OPERADOR)
    pedido = s.get(PedidoAcesso, pedido_id)
    if pedido is None:
        raise NaoEncontrado
    if pedido.situacao != 'aguardando':
        raise ErroDeNegocio('Este pedido já foi decidido.')
    return pedido


def _avisar(s: Session, pedido: PedidoAcesso, texto: str):
    emails.enviar(s, TipoEmail.ACESSO_DECIDIDO, para_nome=pedido.pedido_por.nome, para_email=pedido.pedido_por.email,
                  assunto=f'Pedido sobre {pedido.nome}: {texto.split(".")[0].lower()}', corpo=texto, link='/conta',
                  rotulo_link='Ver em Minha conta')  # fmt: skip


def aprovar(s: Session, operador: Usuario, pedido_id: int) -> PedidoAcesso:
    pedido = _pedido(s, operador, pedido_id)
    membro: Membro = pedido.membro
    if pedido.tipo == 'inclusao':
        erros = membros._conflito_de_pessoa(s, pedido.cpf, pedido.email, pedido.nome)
        if erros:
            raise ErroDeNegocio(' '.join(erros))
        if any(v.usuario.cpf == pedido.cpf for v in membro.vinculos):
            raise ErroDeNegocio('Esta pessoa já age por este membro.')
        dados = membros.DadosPessoa(pedido.nome, pedido.cpf, pedido.email, pedido.funcao, pedido.assina, pedido.perfil)
        vinculo = Vinculo(usuario=membros._pessoa(s, dados, membro), funcao=pedido.funcao, assina=pedido.assina,
                          perfil=pedido.perfil)  # fmt: skip
        membro.vinculos.append(vinculo)
        s.flush()
        pedido.vinculo_id = vinculo.id
        descricao = f'Inclusão de {pedido.nome} em {membro.nome} aprovada'
        texto = (f'Aprovado. {pedido.nome} foi incluído em {membro.nome} e recebeu o e-mail para entrar. No primeiro '
                 'acesso, aceita os termos do Clube.')  # fmt: skip
    else:
        vinculo = s.get(Vinculo, pedido.vinculo_id) if pedido.vinculo_id else None
        if vinculo is not None:
            restantes = [v for v in membro.vinculos if v.id != vinculo.id]
            if not any(v.perfil == PerfilVinculo.ADMINISTRADOR for v in restantes):
                raise ErroDeNegocio('O membro ficaria sem administrador. Inclua outro antes.')
            membro.vinculos.remove(vinculo)
        descricao = f'Saída de {pedido.nome} de {membro.nome} aprovada'
        texto = f'Aprovado. {pedido.nome} não age mais por {membro.nome}.'
    pedido.situacao, pedido.decidido_por_id, pedido.decidido_em = 'aprovado', operador.id, _agora()
    eventos.registrar(s, autor=operador, tipo='acesso_aprovado', entidade='membro', entidade_id=membro.id,
                      descricao=descricao, dados={'pedido': pedido.id})  # fmt: skip
    _avisar(s, pedido, texto)
    return pedido


def recusar(s: Session, operador: Usuario, pedido_id: int, motivo: str) -> PedidoAcesso:
    pedido = _pedido(s, operador, pedido_id)
    if not (motivo or '').strip():
        raise ErroDeNegocio('Diga o motivo: o administrador do membro recebe a resposta.')
    pedido.situacao, pedido.decidido_por_id, pedido.decidido_em = 'recusado', operador.id, _agora()
    pedido.motivo_recusa = motivo.strip()
    acao = 'inclusão' if pedido.tipo == 'inclusao' else 'saída'
    eventos.registrar(s, autor=operador, tipo='acesso_recusado', entidade='membro', entidade_id=pedido.membro_id,
                      descricao=f'Pedido de {acao} de {pedido.nome} em {pedido.membro.nome} recusado: {motivo.strip()}',
                      dados={'pedido': pedido.id})  # fmt: skip
    _avisar(s, pedido, f'Recusado. O backoffice não aprovou a {acao} de {pedido.nome}: {motivo.strip()}')
    return pedido


def pessoas(s: Session, operador: Usuario) -> list[Usuario]:
    """Todas as pessoas com acesso de membro, com os vínculos: a tela Pessoas do backoffice (I)."""
    exigir_papel(operador, Papel.OPERADOR)
    return list(s.scalars(
        select(Usuario).options(selectinload(Usuario.vinculos).selectinload(Vinculo.membro))
        .where(Usuario.papel == Papel.MEMBRO).order_by(Usuario.nome)
    ))  # fmt: skip
