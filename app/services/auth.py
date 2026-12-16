from datetime import UTC, datetime

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import config
from app.domain.models import Usuario

_hasher = PasswordHasher()


def gerar_hash(senha: str) -> str:
    return _hasher.hash(senha)


def autenticar(s: Session, email: str, senha: str) -> Usuario | None:
    usuario = s.scalar(select(Usuario).where(Usuario.email == email.strip().lower()))
    if usuario is None or not usuario.ativo or usuario.senha_hash is None:
        # Mesmo custo de hash com ou sem usuário, para não revelar quais e-mails existem
        _hasher.hash(senha)
        return None
    try:
        _hasher.verify(usuario.senha_hash, senha)
    except VerificationError:
        return None
    return usuario


def registrar_acesso(s: Session, usuario: Usuario):
    """Guarda o acesso anterior, que o Início mostra ("seu último acesso foi em...")."""
    usuario.acesso_anterior_em = usuario.ultimo_acesso_em
    usuario.ultimo_acesso_em = datetime.now(UTC)


def buscar(s: Session, usuario_id: int) -> Usuario | None:
    usuario = s.get(Usuario, usuario_id)
    return usuario if usuario and usuario.ativo else None


# Personas de demonstração (scripts.seed). Só elas entram sem senha, e só com CLUBE_LOGIN_DEMO ligado
PERSONAS_DEMO = [
    ('jose@membro.demo', 'José', 'Produtor, emite CPR'),
    ('rodrigo@membro.demo', 'Rodrigo', 'Tostado, procurador, assina'),
    ('fernanda@membro.demo', 'Fernanda', 'Tostado, sócia, assina junto'),
    ('bruno@membro.demo', 'Bruno', 'Tostado, opera sem assinar'),
    ('rogerio@membro.demo', 'Rogério', 'Corretor'),
    ('beatriz@membro.demo', 'Beatriz', 'Corretora do comprador'),
    ('helena@membro.demo', 'Helena', 'Cooperativa e produtora'),
    ('claudia.ferraz@membro.demo', 'Cláudia F.', 'Monte Verde, compra'),
    ('paulo@membro.demo', 'Paulo', 'Café Aurora, compra'),
    ('marta@membro.demo', 'Marta', 'Produtora, sem CPR'),
    ('claudia@backoffice.demo', 'Cláudia', 'Backoffice, operadora'),
]


def login_demo_ligado() -> bool:
    return config().login_demo


def autenticar_demo(s: Session, email: str) -> Usuario | None:
    if not login_demo_ligado() or email not in {e for e, _, _ in PERSONAS_DEMO}:
        return None
    usuario = s.scalar(select(Usuario).where(Usuario.email == email))
    return usuario if usuario and usuario.ativo else None
