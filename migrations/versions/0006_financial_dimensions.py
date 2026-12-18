"""financial_dimensions

Revision ID: 0006_financial_dimensions
Revises: 0005_chart_of_accounts_ledger
Create Date: 2026-12-18 21:00:32.134973
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0006_financial_dimensions'
down_revision = '0005_chart_of_accounts_ledger'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('financial_dimension',
    sa.Column('code', sa.String(length=30), nullable=False),
    sa.Column('name', sa.Text(), nullable=False),
    sa.Column('display_order', sa.SmallInteger(), nullable=False),
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('display_order BETWEEN 1 AND 6', name=op.f('ck_financial_dimension_display_order_range')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_financial_dimension')),
    sa.UniqueConstraint('code', name='uq_financial_dimension_code'),
    sa.UniqueConstraint('display_order', name='uq_financial_dimension_display_order')
    )
    op.create_table('dimension_value',
    sa.Column('dimension_id', sa.UUID(), nullable=False),
    sa.Column('value', sa.String(length=20), nullable=False),
    sa.Column('name', sa.Text(), nullable=False),
    sa.Column('is_active', sa.Boolean(), server_default=sa.text('true'), nullable=False),
    sa.Column('is_header', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    sa.Column('derived_value_id', sa.UUID(), nullable=True),
    sa.Column('is_default', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    sa.Column('attributes', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('derived_value_id <> id', name=op.f('ck_dimension_value_not_self_derived')),
    sa.ForeignKeyConstraint(['derived_value_id'], ['dimension_value.id'], name=op.f('fk_dimension_value_derived_value_id_dimension_value')),
    sa.ForeignKeyConstraint(['dimension_id'], ['financial_dimension.id'], name=op.f('fk_dimension_value_dimension_id_financial_dimension')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_dimension_value')),
    sa.UniqueConstraint('dimension_id', 'value', name='uq_dimension_value_dimension_value')
    )
    op.create_index(op.f('ix_dimension_value_derived_value_id'), 'dimension_value', ['derived_value_id'], unique=False)
    op.create_index('uq_dimension_value_one_default', 'dimension_value', ['dimension_id'], unique=True, postgresql_where=sa.text('is_default'))
    op.create_table('account_dimension_rule',
    sa.Column('main_account_id', sa.UUID(), nullable=False),
    sa.Column('dimension_id', sa.UUID(), nullable=False),
    sa.Column('rule', sa.Text(), nullable=False),
    sa.Column('value_id', sa.UUID(), nullable=True),
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("(rule IN ('FIXED', 'REQUIRED_EXCLUDING', 'DERIVED') AND value_id IS NOT NULL) OR (rule NOT IN ('FIXED', 'REQUIRED_EXCLUDING', 'DERIVED') AND value_id IS NULL)", name=op.f('ck_account_dimension_rule_value_by_rule')),
    sa.CheckConstraint("rule IN ('REQUIRED', 'OPTIONAL', 'FORBIDDEN', 'FIXED', 'REQUIRED_EXCLUDING', 'DERIVED', 'DERIVED_FROM_TYPE_MISSION')", name=op.f('ck_account_dimension_rule_rule_values')),
    sa.ForeignKeyConstraint(['dimension_id'], ['financial_dimension.id'], name=op.f('fk_account_dimension_rule_dimension_id_financial_dimension')),
    sa.ForeignKeyConstraint(['main_account_id'], ['main_account.id'], name=op.f('fk_account_dimension_rule_main_account_id_main_account')),
    sa.ForeignKeyConstraint(['value_id'], ['dimension_value.id'], name=op.f('fk_account_dimension_rule_value_id_dimension_value')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_account_dimension_rule')),
    sa.UniqueConstraint('main_account_id', 'dimension_id', name='uq_account_dimension_rule_account_dimension')
    )
    op.create_index(op.f('ix_account_dimension_rule_dimension_id'), 'account_dimension_rule', ['dimension_id'], unique=False)
    op.create_index(op.f('ix_account_dimension_rule_value_id'), 'account_dimension_rule', ['value_id'], unique=False)
    op.create_table('dimension_value_legal_entity',
    sa.Column('dimension_value_id', sa.UUID(), nullable=False),
    sa.Column('legal_entity_id', sa.UUID(), nullable=False),
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['dimension_value_id'], ['dimension_value.id'], name=op.f('fk_dimension_value_legal_entity_dimension_value_id_dimension_value')),
    sa.ForeignKeyConstraint(['legal_entity_id'], ['legal_entity.id'], name=op.f('fk_dimension_value_legal_entity_legal_entity_id_legal_entity')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_dimension_value_legal_entity')),
    sa.UniqueConstraint('dimension_value_id', 'legal_entity_id', name='uq_dimension_value_legal_entity_pair')
    )
    op.create_index(op.f('ix_dimension_value_legal_entity_legal_entity_id'), 'dimension_value_legal_entity', ['legal_entity_id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_dimension_value_legal_entity_legal_entity_id'), table_name='dimension_value_legal_entity')
    op.drop_table('dimension_value_legal_entity')
    op.drop_index(op.f('ix_account_dimension_rule_value_id'), table_name='account_dimension_rule')
    op.drop_index(op.f('ix_account_dimension_rule_dimension_id'), table_name='account_dimension_rule')
    op.drop_table('account_dimension_rule')
    op.drop_index('uq_dimension_value_one_default', table_name='dimension_value', postgresql_where=sa.text('is_default'))
    op.drop_index(op.f('ix_dimension_value_derived_value_id'), table_name='dimension_value')
    op.drop_table('dimension_value')
    op.drop_table('financial_dimension')
