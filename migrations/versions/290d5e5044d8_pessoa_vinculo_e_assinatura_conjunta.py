"""pessoa vinculo e assinatura conjunta

Revision ID: 290d5e5044d8
Revises: 9f899e97eaf0
Create Date: 2026-11-05 22:22:53.425354

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '290d5e5044d8'
down_revision: Union[str, Sequence[str], None] = '9f899e97eaf0'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Pessoa (usuario) e membro separados pelo vínculo N:N. Cada membro existente vira um vínculo com o login dele."""
    op.add_column('usuario', sa.Column('cpf', sa.String(11), nullable=True))
    op.create_unique_constraint('usuario_cpf_key', 'usuario', ['cpf'])
    op.create_table(
        'vinculo',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('usuario_id', sa.Integer(), nullable=False),
        sa.Column('membro_id', sa.Integer(), nullable=False),
        sa.Column('funcao', sa.String(100), nullable=False),
        sa.Column('assina', sa.Boolean(), nullable=False),
        sa.Column('termos_aceitos_em', sa.DateTime(timezone=True), nullable=True),
        sa.Column('termos_versao', sa.String(20), nullable=True),
        sa.Column('criado_em', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['membro_id'], ['membro.id']),
        sa.ForeignKeyConstraint(['usuario_id'], ['usuario.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('usuario_id', 'membro_id'),
    )
    op.execute("""
        INSERT INTO vinculo (usuario_id, membro_id, funcao, assina, termos_aceitos_em, termos_versao)
        SELECT usuario_id, id, COALESCE(representante_cargo, 'Titular'), true, termos_aceitos_em, termos_versao
        FROM membro
    """)
    op.execute("""
        UPDATE usuario u SET cpf = CASE WHEN m.tipo_pessoa = 'PF' THEN m.documento ELSE m.representante_cpf END
        FROM membro m WHERE m.usuario_id = u.id
    """)

    op.add_column('membro', sa.Column('ativo', sa.Boolean(), nullable=True))
    op.execute('UPDATE membro m SET ativo = u.ativo FROM usuario u WHERE u.id = m.usuario_id')
    op.alter_column('membro', 'ativo', nullable=False)

    op.add_column('assinatura', sa.Column('usuario_id', sa.Integer(), nullable=True))
    op.execute('UPDATE assinatura a SET usuario_id = m.usuario_id FROM membro m WHERE m.id = a.membro_id')
    op.alter_column('assinatura', 'usuario_id', nullable=False)
    op.create_foreign_key('assinatura_usuario_id_fkey', 'assinatura', 'usuario', ['usuario_id'], ['id'])
    op.drop_constraint('assinatura_envelope_id_membro_id_key', 'assinatura', type_='unique')
    op.create_unique_constraint(
        'assinatura_envelope_id_membro_id_usuario_id_key', 'assinatura', ['envelope_id', 'membro_id', 'usuario_id']
    )

    op.drop_constraint('membro_usuario_id_fkey', 'membro', type_='foreignkey')
    op.drop_constraint('membro_usuario_id_key', 'membro', type_='unique')
    for coluna in ('usuario_id', 'representante_nome', 'representante_cpf', 'representante_cargo',
                   'termos_aceitos_em', 'termos_versao'):  # fmt: skip
        op.drop_column('membro', coluna)


def downgrade() -> None:
    raise NotImplementedError('Sem volta: o vínculo N:N não cabe no modelo antigo de um login por membro.')
