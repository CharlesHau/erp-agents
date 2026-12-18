"""rule_defaults

Valeur par defaut et modifiabilite par compte et par dimension (T-013, ADR-004).

Revision ID: 0008_rule_defaults
Revises: 0007_dimension_combination
Create Date: 2026-12-18 23:00:00.000000
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = '0008_rule_defaults'
down_revision = '0007_dimension_combination'
branch_labels = None
depends_on = None

TABLE = 'account_dimension_rule'


def upgrade() -> None:
    # is_editable : ajout nullable, initialisation selon la regle, puis NOT NULL.
    op.add_column(TABLE, sa.Column('is_editable', sa.Boolean(), nullable=True))
    op.execute(
        f"UPDATE {TABLE} SET is_editable = "
        "(rule IN ('REQUIRED', 'OPTIONAL', 'REQUIRED_EXCLUDING', 'FORBIDDEN'))"
    )
    # Pas de defaut serveur : le service fixe is_editable selon la regle (ADR-004 decision 2).
    op.alter_column(TABLE, 'is_editable', existing_type=sa.Boolean(), nullable=False)

    op.add_column(TABLE, sa.Column('default_value_id', postgresql.UUID(as_uuid=True), nullable=True))
    op.create_foreign_key(
        op.f('fk_account_dimension_rule_default_value_id_dimension_value'),
        TABLE, 'dimension_value', ['default_value_id'], ['id'],
    )
    op.create_index(
        op.f('ix_account_dimension_rule_default_value_id'), TABLE, ['default_value_id'], unique=False
    )

    op.create_check_constraint(
        op.f('ck_account_dimension_rule_default_by_rule'), TABLE,
        "default_value_id IS NULL OR rule IN ('REQUIRED', 'OPTIONAL', 'REQUIRED_EXCLUDING')",
    )
    op.create_check_constraint(
        op.f('ck_account_dimension_rule_editable_by_rule'), TABLE,
        "NOT (is_editable AND rule IN ('FIXED', 'DERIVED_FROM_TYPE_MISSION'))",
    )
    op.create_check_constraint(
        op.f('ck_account_dimension_rule_default_not_excluded'), TABLE,
        "NOT (rule = 'REQUIRED_EXCLUDING' AND default_value_id = value_id)",
    )


def downgrade() -> None:
    op.drop_constraint(op.f('ck_account_dimension_rule_default_not_excluded'), TABLE, type_='check')
    op.drop_constraint(op.f('ck_account_dimension_rule_editable_by_rule'), TABLE, type_='check')
    op.drop_constraint(op.f('ck_account_dimension_rule_default_by_rule'), TABLE, type_='check')
    op.drop_index(op.f('ix_account_dimension_rule_default_value_id'), table_name=TABLE)
    op.drop_constraint(
        op.f('fk_account_dimension_rule_default_value_id_dimension_value'), TABLE, type_='foreignkey'
    )
    op.drop_column(TABLE, 'default_value_id')
    op.drop_column(TABLE, 'is_editable')
