"""armazens credenciados

Revision ID: 52246e428c54
Revises: 093f563a06c2
Create Date: 2026-11-05 23:20:13.834732

"""
from datetime import date
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '52246e428c54'
down_revision: Union[str, Sequence[str], None] = '093f563a06c2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


# A lista fixa que existia em app/domain/catalogos.py, para ligar os registros que já a usavam
LISTA_FIXA = [
    ('Armazéns Gerais Varginha', 'Armazéns Gerais Varginha Ltda', '31408520000161', 'Sul de Minas', 'Varginha'),
    ('Armazéns Gerais Três Pontas', 'Armazéns Gerais Três Pontas Ltda', '31408521000106', 'Sul de Minas', 'Três Pontas'),
    ('Armazém Geral Patrocínio', 'Armazém Geral Patrocínio Ltda', '31408522000150', 'Cerrado Mineiro', 'Patrocínio'),
    ('Armazém Geral Franca', 'Armazém Geral Franca Ltda', '31408523000103', 'Mogiana', 'Franca'),
]


def upgrade() -> None:
    """Armazéns credenciados viram cadastro do backoffice, no lugar da lista fixa no código."""
    armazem = op.create_table(
        'armazem',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('nome', sa.String(35), nullable=False),
        sa.Column('razao_social', sa.String(200), nullable=False),
        sa.Column('cnpj', sa.String(14), nullable=False),
        sa.Column('regiao', sa.String(50), nullable=False),
        sa.Column('cidade', sa.String(100), nullable=False),
        sa.Column('uf', sa.String(2), nullable=False),
        sa.Column('capacidade_sacas', sa.Integer(), nullable=True),
        sa.Column('observacao', sa.String(1000), nullable=True),
        sa.Column('situacao', sa.String(20), nullable=False),
        sa.Column('motivo_situacao', sa.String(500), nullable=True),
        sa.Column('credenciado_em', sa.Date(), nullable=False),
        sa.Column('criado_em', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('cnpj'),
        sa.UniqueConstraint('nome'),
    )
    op.bulk_insert(
        armazem,
        [
            dict(nome=n, razao_social=r, cnpj=c, regiao=g, cidade=cidade, uf='SP' if cidade == 'Franca' else 'MG',
                 situacao='ATIVO', credenciado_em=date(2026, 3, 14))
            for n, r, c, g, cidade in LISTA_FIXA
        ],
    )  # fmt: skip
    op.add_column('registro', sa.Column('armazem_id', sa.Integer(), nullable=True))
    op.create_foreign_key('registro_armazem_id_fkey', 'registro', 'armazem', ['armazem_id'], ['id'])
    op.execute('UPDATE registro r SET armazem_id = a.id FROM armazem a WHERE a.nome = r.armazem')


def downgrade() -> None:
    op.drop_constraint('registro_armazem_id_fkey', 'registro', type_='foreignkey')
    op.drop_column('registro', 'armazem_id')
    op.drop_table('armazem')
