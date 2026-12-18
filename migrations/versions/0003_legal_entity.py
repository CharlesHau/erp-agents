"""legal_entity table

Revision ID: 0003_legal_entity
Revises: 0002_currency_exchange_rate
Create Date: 2026-12-18 21:00:00.000000
"""
from alembic import op
import sqlalchemy as sa


revision = '0003_legal_entity'
down_revision = '0002_currency_exchange_rate'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('legal_entity',
    sa.Column('code', sa.String(length=4), nullable=False),
    sa.Column('name', sa.Text(), nullable=False),
    sa.Column('country_code', sa.CHAR(length=2), nullable=False),
    sa.Column('accounting_currency_id', sa.UUID(), nullable=False),
    sa.Column('is_active', sa.Boolean(), server_default=sa.text('true'), nullable=False),
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['accounting_currency_id'], ['currency.id'], name=op.f('fk_legal_entity_accounting_currency_id_currency')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_legal_entity')),
    sa.UniqueConstraint('code', name='uq_legal_entity_code')
    )
    op.create_index(op.f('ix_legal_entity_accounting_currency_id'), 'legal_entity', ['accounting_currency_id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_legal_entity_accounting_currency_id'), table_name='legal_entity')
    op.drop_table('legal_entity')
