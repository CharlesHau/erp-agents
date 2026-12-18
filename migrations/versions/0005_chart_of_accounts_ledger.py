"""chart_of_accounts_ledger

Revision ID: 0005_chart_of_accounts_ledger
Revises: 0004_fiscal_calendar
Create Date: 2026-12-18 20:35:58.969521
"""
from alembic import op
import sqlalchemy as sa


revision = '0005_chart_of_accounts_ledger'
down_revision = '0004_fiscal_calendar'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('chart_of_accounts',
    sa.Column('code', sa.String(length=20), nullable=False),
    sa.Column('name', sa.Text(), nullable=False),
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_chart_of_accounts')),
    sa.UniqueConstraint('code', name='uq_chart_of_accounts_code')
    )
    op.create_table('reporting_nature',
    sa.Column('code', sa.String(length=4), nullable=False),
    sa.Column('name', sa.Text(), nullable=False),
    sa.Column('is_header', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    sa.Column('parent_id', sa.UUID(), nullable=True),
    sa.Column('excluded_from_financial_statements', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('NOT (is_header AND parent_id IS NOT NULL)', name=op.f('ck_reporting_nature_header_has_no_parent')),
    sa.ForeignKeyConstraint(['parent_id'], ['reporting_nature.id'], name=op.f('fk_reporting_nature_parent_id_reporting_nature')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_reporting_nature')),
    sa.UniqueConstraint('code', name='uq_reporting_nature_code')
    )
    op.create_index(op.f('ix_reporting_nature_parent_id'), 'reporting_nature', ['parent_id'], unique=False)
    op.create_table('main_account',
    sa.Column('chart_of_accounts_id', sa.UUID(), nullable=False),
    sa.Column('account_number', sa.CHAR(length=6), nullable=False),
    sa.Column('account_class', sa.CHAR(length=1), nullable=False),
    sa.Column('name', sa.Text(), nullable=False),
    sa.Column('account_type', sa.Text(), nullable=False),
    sa.Column('origin', sa.Text(), nullable=True),
    sa.Column('reporting_nature_id', sa.UUID(), nullable=True),
    sa.Column('allow_manual_entry', sa.Boolean(), server_default=sa.text('true'), nullable=False),
    sa.Column('is_control_account', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    sa.Column('party_group_code', sa.String(length=20), nullable=True),
    sa.Column('is_bank', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    sa.Column('is_fixed_asset', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    sa.Column('requires_reversal_date', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    sa.Column('must_be_zero_at_closing', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    sa.Column('is_statistical', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    sa.Column('posting_event', sa.String(length=10), nullable=True),
    sa.Column('is_active', sa.Boolean(), server_default=sa.text('true'), nullable=False),
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("(account_class = '8') = (account_type = 'STATISTICAL')", name=op.f('ck_main_account_class8_iff_statistical')),
    sa.CheckConstraint("(account_type IN ('EXPENSE', 'REVENUE') AND reporting_nature_id IS NOT NULL) OR (account_type IN ('ASSET', 'LIABILITY', 'ASSET_LIABILITY', 'EQUITY') AND reporting_nature_id IS NULL) OR account_type = 'STATISTICAL'", name=op.f('ck_main_account_nature_by_type')),
    sa.CheckConstraint('party_group_code IS NULL OR is_control_account', name=op.f('ck_main_account_party_group_requires_control')),
    sa.CheckConstraint("is_statistical = (account_type = 'STATISTICAL')", name=op.f('ck_main_account_statistical_flag')),
    sa.CheckConstraint("account_number ~ '^[0-9]{6}$'", name=op.f('ck_main_account_number_format')),
    sa.CheckConstraint("account_type IN ('ASSET', 'LIABILITY', 'ASSET_LIABILITY', 'EQUITY', 'EXPENSE', 'REVENUE', 'STATISTICAL')", name=op.f('ck_main_account_account_type_values')),
    sa.CheckConstraint('account_class = substr(account_number, 1, 1)', name=op.f('ck_main_account_class_matches_number')),
    sa.ForeignKeyConstraint(['chart_of_accounts_id'], ['chart_of_accounts.id'], name=op.f('fk_main_account_chart_of_accounts_id_chart_of_accounts')),
    sa.ForeignKeyConstraint(['reporting_nature_id'], ['reporting_nature.id'], name=op.f('fk_main_account_reporting_nature_id_reporting_nature')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_main_account')),
    sa.UniqueConstraint('chart_of_accounts_id', 'account_number', name='uq_main_account_chart_number')
    )
    op.create_index(op.f('ix_main_account_account_class'), 'main_account', ['account_class'], unique=False)
    op.create_index(op.f('ix_main_account_reporting_nature_id'), 'main_account', ['reporting_nature_id'], unique=False)
    op.create_table('ledger',
    sa.Column('legal_entity_id', sa.UUID(), nullable=False),
    sa.Column('chart_of_accounts_id', sa.UUID(), nullable=False),
    sa.Column('fiscal_calendar_id', sa.UUID(), nullable=False),
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['chart_of_accounts_id'], ['chart_of_accounts.id'], name=op.f('fk_ledger_chart_of_accounts_id_chart_of_accounts')),
    sa.ForeignKeyConstraint(['fiscal_calendar_id'], ['fiscal_calendar.id'], name=op.f('fk_ledger_fiscal_calendar_id_fiscal_calendar')),
    sa.ForeignKeyConstraint(['legal_entity_id'], ['legal_entity.id'], name=op.f('fk_ledger_legal_entity_id_legal_entity')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_ledger')),
    sa.UniqueConstraint('legal_entity_id', name='uq_ledger_legal_entity_id')
    )
    op.create_index(op.f('ix_ledger_chart_of_accounts_id'), 'ledger', ['chart_of_accounts_id'], unique=False)
    op.create_index(op.f('ix_ledger_fiscal_calendar_id'), 'ledger', ['fiscal_calendar_id'], unique=False)

    # ADR-003 decision 4: status rows only exist for entities with a ledger.
    # Rows of entities without a ledger are deleted (dev/test data only).
    # NOTE: downgrade does NOT recreate these rows.
    op.execute(
        "DELETE FROM ledger_period_status "
        "WHERE legal_entity_id NOT IN (SELECT legal_entity_id FROM ledger)"
    )


def downgrade() -> None:
    # Schema only: the ledger_period_status rows deleted by upgrade() are not recreated.
    op.drop_index(op.f('ix_ledger_fiscal_calendar_id'), table_name='ledger')
    op.drop_index(op.f('ix_ledger_chart_of_accounts_id'), table_name='ledger')
    op.drop_table('ledger')
    op.drop_index(op.f('ix_main_account_reporting_nature_id'), table_name='main_account')
    op.drop_index(op.f('ix_main_account_account_class'), table_name='main_account')
    op.drop_table('main_account')
    op.drop_index(op.f('ix_reporting_nature_parent_id'), table_name='reporting_nature')
    op.drop_table('reporting_nature')
    op.drop_table('chart_of_accounts')
