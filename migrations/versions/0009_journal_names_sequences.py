"""journal_names_sequences

Sequences de numerotation, noms de journaux et sequence de journal du ledger (T-008).

Revision ID: 0009_journal_names_sequences
Revises: 0008_rule_defaults
Create Date: 2026-12-19 10:00:00.000000
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = '0009_journal_names_sequences'
down_revision = '0008_rule_defaults'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'number_sequence',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('legal_entity_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('code', sa.String(length=20), nullable=False),
        sa.Column('name', sa.Text(), nullable=False),
        sa.Column('prefix', sa.String(length=10), server_default=sa.text("''"), nullable=False),
        sa.Column('padding', sa.SmallInteger(), server_default=sa.text('6'), nullable=False),
        sa.Column('next_number', sa.BigInteger(), server_default=sa.text('1'), nullable=False),
        sa.Column('last_allocated', sa.BigInteger(), nullable=True),
        sa.Column('is_active', sa.Boolean(), server_default=sa.text('true'), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint('next_number >= 1', name=op.f('ck_number_sequence_next_number_positive')),
        sa.CheckConstraint('padding BETWEEN 1 AND 12', name=op.f('ck_number_sequence_padding_range')),
        sa.CheckConstraint(
            'last_allocated IS NULL OR last_allocated < next_number',
            name=op.f('ck_number_sequence_last_allocated_before_next'),
        ),
        sa.ForeignKeyConstraint(
            ['legal_entity_id'], ['legal_entity.id'],
            name=op.f('fk_number_sequence_legal_entity_id_legal_entity'),
        ),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_number_sequence')),
        sa.UniqueConstraint('legal_entity_id', 'code', name=op.f('uq_number_sequence_entity_code')),
        sa.UniqueConstraint('id', 'legal_entity_id', name=op.f('uq_number_sequence_id_entity')),
    )

    op.create_table(
        'journal_name',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('legal_entity_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('code', sa.String(length=10), nullable=False),
        sa.Column('description', sa.Text(), nullable=False),
        sa.Column('journal_type', sa.String(length=20), server_default=sa.text("'GENERAL'"), nullable=False),
        sa.Column('voucher_sequence_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('is_active', sa.Boolean(), server_default=sa.text('true'), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint("journal_type IN ('GENERAL')", name=op.f('ck_journal_name_journal_type_values')),
        sa.ForeignKeyConstraint(
            ['legal_entity_id'], ['legal_entity.id'],
            name=op.f('fk_journal_name_legal_entity_id_legal_entity'),
        ),
        sa.ForeignKeyConstraint(
            ['voucher_sequence_id', 'legal_entity_id'],
            ['number_sequence.id', 'number_sequence.legal_entity_id'],
            name=op.f('fk_journal_name_voucher_sequence_entity'),
        ),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_journal_name')),
        sa.UniqueConstraint('legal_entity_id', 'code', name=op.f('uq_journal_name_entity_code')),
    )
    op.create_index(op.f('ix_journal_name_legal_entity_id'), 'journal_name', ['legal_entity_id'], unique=False)
    op.create_index(
        op.f('ix_journal_name_voucher_sequence_id'), 'journal_name', ['voucher_sequence_id'], unique=False
    )

    op.add_column('ledger', sa.Column('journal_sequence_id', postgresql.UUID(as_uuid=True), nullable=True))
    op.create_index(op.f('ix_ledger_journal_sequence_id'), 'ledger', ['journal_sequence_id'], unique=False)
    op.create_foreign_key(
        op.f('fk_ledger_journal_sequence_entity'), 'ledger', 'number_sequence',
        ['journal_sequence_id', 'legal_entity_id'], ['id', 'legal_entity_id'],
    )


def downgrade() -> None:
    op.drop_constraint(op.f('fk_ledger_journal_sequence_entity'), 'ledger', type_='foreignkey')
    op.drop_index(op.f('ix_ledger_journal_sequence_id'), table_name='ledger')
    op.drop_column('ledger', 'journal_sequence_id')

    op.drop_index(op.f('ix_journal_name_voucher_sequence_id'), table_name='journal_name')
    op.drop_index(op.f('ix_journal_name_legal_entity_id'), table_name='journal_name')
    op.drop_table('journal_name')
    op.drop_table('number_sequence')
