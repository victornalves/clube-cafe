"""signatarios da empresa na proposta

Revision ID: 093f563a06c2
Revises: 290d5e5044d8
Create Date: 2026-11-05 22:36:17.326384

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '093f563a06c2'
down_revision: Union[str, Sequence[str], None] = '290d5e5044d8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Na PJ, cada pessoa que assina pela empresa é um signatário da proposta, com CPF e função."""
    op.add_column('signatario_proposta', sa.Column('cpf', sa.String(11), nullable=True))
    op.add_column('signatario_proposta', sa.Column('funcao', sa.String(100), nullable=True))
    op.execute("""
        UPDATE signatario_proposta sp
        SET cpf = CASE WHEN p.tipo_pessoa = 'PJ' THEN p.representante_cpf ELSE p.documento END,
            funcao = CASE WHEN p.tipo_pessoa = 'PJ' THEN 'Representante' END
        FROM proposta_adesao p
        WHERE p.id = sp.proposta_id AND sp.papel = 'candidato'
    """)
    op.drop_column('proposta_adesao', 'representante_nome')
    op.drop_column('proposta_adesao', 'representante_cpf')


def downgrade() -> None:
    raise NotImplementedError('Sem volta: a proposta de PJ pode ter mais de uma pessoa que assina.')
