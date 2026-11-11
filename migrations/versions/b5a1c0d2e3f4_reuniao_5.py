"""reuniao 5: dois corretores, valor adiantado, exterior, coordenadas, atuacao e termos na adesao

Revision ID: b5a1c0d2e3f4
Revises: a4051e0b7755
Create Date: 2026-11-11 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b5a1c0d2e3f4'
down_revision: Union[str, Sequence[str], None] = 'a4051e0b7755'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Dois corretores: o corretor único de antes atendia os dois lados
    op.add_column('registro', sa.Column('corretor_vendedor_id', sa.Integer(), sa.ForeignKey('membro.id')))
    op.add_column('registro', sa.Column('corretor_comprador_id', sa.Integer(), sa.ForeignKey('membro.id')))
    op.execute('UPDATE registro SET corretor_vendedor_id = corretor_id, corretor_comprador_id = corretor_id')
    op.drop_column('registro', 'corretor_id')

    # Valor adiantado: o que já estava marcado era sem valor; vale como adiantamento total
    op.add_column('registro', sa.Column('valor_adiantado', sa.Numeric(14, 2)))
    op.execute(
        'UPDATE registro SET valor_adiantado = sacas * preco_saca '
        'WHERE pagamento_adiantado AND sacas IS NOT NULL AND preco_saca IS NOT NULL'
    )

    for tabela in ('membro', 'proposta_adesao'):
        op.add_column(tabela, sa.Column('pais', sa.String(60), nullable=False, server_default='Brasil'))
        op.add_column(tabela, sa.Column('latitude', sa.Numeric(9, 6)))
        op.add_column(tabela, sa.Column('longitude', sa.Numeric(9, 6)))
    op.add_column('proposta_adesao', sa.Column('termos_aceitos_em', sa.DateTime(timezone=True)))

    # Atuação: sai exportadora (vira comerciante), torrefadora vira industrial
    op.execute("UPDATE proposta_adesao SET atuacao = 'COMERCIANTE' WHERE atuacao = 'EXPORTADORA'")
    op.execute("UPDATE proposta_adesao SET atuacao = 'INDUSTRIAL' WHERE atuacao = 'TORREFADORA'")


def downgrade() -> None:
    op.execute("UPDATE proposta_adesao SET atuacao = 'TORREFADORA' WHERE atuacao = 'INDUSTRIAL'")
    op.execute("UPDATE proposta_adesao SET atuacao = 'EXPORTADORA' WHERE atuacao = 'COMERCIANTE'")
    op.drop_column('proposta_adesao', 'termos_aceitos_em')
    for tabela in ('membro', 'proposta_adesao'):
        op.drop_column(tabela, 'longitude')
        op.drop_column(tabela, 'latitude')
        op.drop_column(tabela, 'pais')
    op.drop_column('registro', 'valor_adiantado')
    op.add_column('registro', sa.Column('corretor_id', sa.Integer(), sa.ForeignKey('membro.id')))
    op.execute('UPDATE registro SET corretor_id = COALESCE(corretor_vendedor_id, corretor_comprador_id)')
    op.drop_column('registro', 'corretor_comprador_id')
    op.drop_column('registro', 'corretor_vendedor_id')
