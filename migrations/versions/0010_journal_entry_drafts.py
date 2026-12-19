"""journal_entry_drafts

Journal en saisie : journal_header et journal_line (T-009).

Revision ID: 0010_journal_entry_drafts
Revises: 0009_journal_names_sequences
Create Date: 2026-12-19 14:00:00.000000
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = '0010_journal_entry_drafts'
down_revision = '0009_journal_names_sequences'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Cibles des FK composites. dimension_combination est immuable (triggers UPDATE/DELETE/TRUNCATE) :
    # ajouter une contrainte d'unicite ne modifie aucune ligne.
    op.create_unique_constraint(
        op.f('uq_journal_name_id_entity'), 'journal_name', ['id', 'legal_entity_id']
    )
    op.create_unique_constraint(
        op.f('uq_dimension_combination_id_account'), 'dimension_combination', ['id', 'main_account_id']
    )

    op.create_table(
        'journal_header',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('legal_entity_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('journal_name_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('journal_number', sa.String(length=30), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('status', sa.String(length=10), server_default=sa.text("'DRAFT'"), nullable=False),
        sa.Column('posted_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint("status IN ('DRAFT', 'POSTED')", name=op.f('ck_journal_header_status_values')),
        sa.CheckConstraint(
            "(status = 'POSTED') = (posted_at IS NOT NULL)",
            name=op.f('ck_journal_header_posted_at_iff_posted'),
        ),
        sa.ForeignKeyConstraint(
            ['legal_entity_id'], ['legal_entity.id'],
            name=op.f('fk_journal_header_legal_entity_id_legal_entity'),
        ),
        sa.ForeignKeyConstraint(
            ['journal_name_id', 'legal_entity_id'],
            ['journal_name.id', 'journal_name.legal_entity_id'],
            name=op.f('fk_journal_header_journal_name_entity'),
        ),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_journal_header')),
        sa.UniqueConstraint('legal_entity_id', 'journal_number', name=op.f('uq_journal_header_entity_number')),
    )
    op.create_index(op.f('ix_journal_header_legal_entity_id'), 'journal_header', ['legal_entity_id'], unique=False)
    op.create_index(op.f('ix_journal_header_journal_name_id'), 'journal_header', ['journal_name_id'], unique=False)

    op.create_table(
        'journal_line',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('header_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('line_number', sa.Integer(), nullable=False),
        sa.Column('accounting_date', sa.Date(), nullable=False),
        sa.Column('voucher_group', sa.String(length=20), nullable=True),
        sa.Column('main_account_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('dimension_combination_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('transaction_currency_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('debit', sa.Numeric(precision=20, scale=6), nullable=True),
        sa.Column('credit', sa.Numeric(precision=20, scale=6), nullable=True),
        sa.Column('reversal_date', sa.Date(), nullable=True),
        sa.Column('proj_id', sa.String(length=20), nullable=True),
        sa.Column('worker', sa.String(length=20), nullable=True),
        sa.Column('quantity', sa.Numeric(precision=20, scale=6), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint('line_number >= 1', name=op.f('ck_journal_line_line_number_positive')),
        sa.CheckConstraint(
            '(debit IS NOT NULL AND debit > 0 AND credit IS NULL) '
            'OR (credit IS NOT NULL AND credit > 0 AND debit IS NULL)',
            name=op.f('ck_journal_line_debit_xor_credit_positive'),
        ),
        sa.CheckConstraint(
            'quantity IS NULL OR quantity >= 0', name=op.f('ck_journal_line_quantity_non_negative')
        ),
        sa.CheckConstraint(
            'reversal_date IS NULL OR reversal_date > accounting_date',
            name=op.f('ck_journal_line_reversal_after_accounting'),
        ),
        sa.ForeignKeyConstraint(
            ['header_id'], ['journal_header.id'], name=op.f('fk_journal_line_header_id_journal_header')
        ),
        sa.ForeignKeyConstraint(
            ['main_account_id'], ['main_account.id'], name=op.f('fk_journal_line_main_account_id_main_account')
        ),
        sa.ForeignKeyConstraint(
            ['transaction_currency_id'], ['currency.id'],
            name=op.f('fk_journal_line_transaction_currency_id_currency'),
        ),
        sa.ForeignKeyConstraint(
            ['dimension_combination_id', 'main_account_id'],
            ['dimension_combination.id', 'dimension_combination.main_account_id'],
            name=op.f('fk_journal_line_combination_account'),
        ),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_journal_line')),
        sa.UniqueConstraint('header_id', 'line_number', name=op.f('uq_journal_line_header_line')),
    )
    op.create_index(op.f('ix_journal_line_header_id'), 'journal_line', ['header_id'], unique=False)
    op.create_index(op.f('ix_journal_line_main_account_id'), 'journal_line', ['main_account_id'], unique=False)
    op.create_index(
        op.f('ix_journal_line_dimension_combination_id'), 'journal_line', ['dimension_combination_id'], unique=False
    )
    op.create_index(
        op.f('ix_journal_line_transaction_currency_id'), 'journal_line', ['transaction_currency_id'], unique=False
    )
    op.create_index(op.f('ix_journal_line_accounting_date'), 'journal_line', ['accounting_date'], unique=False)


def downgrade() -> None:
    op.drop_table('journal_line')
    op.drop_table('journal_header')
    op.drop_constraint(op.f('uq_dimension_combination_id_account'), 'dimension_combination', type_='unique')
    op.drop_constraint(op.f('uq_journal_name_id_entity'), 'journal_name', type_='unique')
