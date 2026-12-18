"""currency and exchange_rate tables

Revision ID: 0002_currency_exchange_rate
Revises: 0001_baseline
Create Date: 2026-12-18 20:08:42.642799
"""
from alembic import op
import sqlalchemy as sa


revision = '0002_currency_exchange_rate'
down_revision = '0001_baseline'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('currency',
    sa.Column('code', sa.CHAR(length=3), nullable=False),
    sa.Column('name', sa.Text(), nullable=False),
    sa.Column('decimals', sa.SmallInteger(), server_default=sa.text('2'), nullable=False),
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('decimals BETWEEN 0 AND 6', name=op.f('ck_currency_decimals_range')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_currency')),
    sa.UniqueConstraint('code', name='uq_currency_code')
    )
    op.create_table('exchange_rate',
    sa.Column('from_currency_id', sa.UUID(), nullable=False),
    sa.Column('to_currency_id', sa.UUID(), nullable=False),
    sa.Column('rate_type', sa.String(length=20), server_default='DEFAULT', nullable=False),
    sa.Column('valid_from', sa.Date(), nullable=False),
    sa.Column('rate', sa.Numeric(precision=20, scale=10), nullable=False),
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('from_currency_id <> to_currency_id', name=op.f('ck_exchange_rate_currencies_differ')),
    sa.CheckConstraint('rate > 0', name=op.f('ck_exchange_rate_rate_positive')),
    sa.ForeignKeyConstraint(['from_currency_id'], ['currency.id'], name=op.f('fk_exchange_rate_from_currency_id_currency')),
    sa.ForeignKeyConstraint(['to_currency_id'], ['currency.id'], name=op.f('fk_exchange_rate_to_currency_id_currency')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_exchange_rate')),
    sa.UniqueConstraint('from_currency_id', 'to_currency_id', 'rate_type', 'valid_from', name='uq_exchange_rate_pair_type_valid_from')
    )
    op.create_index(op.f('ix_exchange_rate_to_currency_id'), 'exchange_rate', ['to_currency_id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_exchange_rate_to_currency_id'), table_name='exchange_rate')
    op.drop_table('exchange_rate')
    op.drop_table('currency')
