import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    CHAR,
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base
from app.core.models import TimestampMixin, UUIDPrimaryKeyMixin, _utcnow
from app.core.money import Amount, Rate
from app.modules.foundation.models import Currency, FiscalCalendar, FiscalPeriod, LegalEntity


def _bool(default: bool) -> Mapped[bool]:
    return mapped_column(
        Boolean,
        nullable=False,
        default=default,
        server_default=text("true" if default else "false"),
    )


class ChartOfAccounts(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "chart_of_accounts"
    __table_args__ = (UniqueConstraint("code", name="uq_chart_of_accounts_code"),)

    code: Mapped[str] = mapped_column(String(20), nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)


class ReportingNature(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "reporting_nature"
    __table_args__ = (
        UniqueConstraint("code", name="uq_reporting_nature_code"),
        CheckConstraint(
            "NOT (is_header AND parent_id IS NOT NULL)",
            name="header_has_no_parent",
        ),
    )

    code: Mapped[str] = mapped_column(String(4), nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    is_header: Mapped[bool] = _bool(False)
    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("reporting_nature.id"),
        nullable=True,
        index=True,
    )
    excluded_from_financial_statements: Mapped[bool] = _bool(False)

    parent: Mapped["ReportingNature | None"] = relationship(
        back_populates="children", remote_side="ReportingNature.id"
    )
    children: Mapped[list["ReportingNature"]] = relationship(
        back_populates="parent", order_by="ReportingNature.code"
    )


class MainAccount(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "main_account"
    __table_args__ = (
        UniqueConstraint(
            "chart_of_accounts_id",
            "account_number",
            name="uq_main_account_chart_number",
        ),
        CheckConstraint("account_number ~ '^[0-9]{6}$'", name="number_format"),
        CheckConstraint(
            "account_class = substr(account_number, 1, 1)", name="class_matches_number"
        ),
        CheckConstraint(
            "account_type IN ('ASSET', 'LIABILITY', 'ASSET_LIABILITY', 'EQUITY', "
            "'EXPENSE', 'REVENUE', 'STATISTICAL')",
            name="account_type_values",
        ),
        CheckConstraint(
            "(account_class = '8') = (account_type = 'STATISTICAL')",
            name="class8_iff_statistical",
        ),
        CheckConstraint(
            "(account_type IN ('EXPENSE', 'REVENUE') AND reporting_nature_id IS NOT NULL) "
            "OR (account_type IN ('ASSET', 'LIABILITY', 'ASSET_LIABILITY', 'EQUITY') "
            "AND reporting_nature_id IS NULL) "
            "OR account_type = 'STATISTICAL'",
            name="nature_by_type",
        ),
        CheckConstraint(
            "party_group_code IS NULL OR is_control_account",
            name="party_group_requires_control",
        ),
        CheckConstraint(
            "is_statistical = (account_type = 'STATISTICAL')",
            name="statistical_flag",
        ),
    )

    chart_of_accounts_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("chart_of_accounts.id"),
        nullable=False,
    )
    account_number: Mapped[str] = mapped_column(CHAR(6), nullable=False)
    account_class: Mapped[str] = mapped_column(CHAR(1), nullable=False, index=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    account_type: Mapped[str] = mapped_column(Text, nullable=False)
    origin: Mapped[str | None] = mapped_column(Text, nullable=True)
    reporting_nature_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("reporting_nature.id"),
        nullable=True,
        index=True,
    )
    allow_manual_entry: Mapped[bool] = _bool(True)
    is_control_account: Mapped[bool] = _bool(False)
    party_group_code: Mapped[str | None] = mapped_column(String(20), nullable=True)
    is_bank: Mapped[bool] = _bool(False)
    is_fixed_asset: Mapped[bool] = _bool(False)
    requires_reversal_date: Mapped[bool] = _bool(False)
    must_be_zero_at_closing: Mapped[bool] = _bool(False)
    is_statistical: Mapped[bool] = _bool(False)
    posting_event: Mapped[str | None] = mapped_column(String(10), nullable=True)
    is_active: Mapped[bool] = _bool(True)

    chart_of_accounts: Mapped[ChartOfAccounts] = relationship()
    reporting_nature: Mapped[ReportingNature | None] = relationship()


class NumberSequence(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Sequence de numerotation par entite (RG-08)."""

    __tablename__ = "number_sequence"
    __table_args__ = (
        UniqueConstraint("legal_entity_id", "code", name="uq_number_sequence_entity_code"),
        # Cible des FK composites : garantit en base la meme entite (RG-09).
        UniqueConstraint("id", "legal_entity_id", name="uq_number_sequence_id_entity"),
        CheckConstraint("next_number >= 1", name="next_number_positive"),
        CheckConstraint("padding BETWEEN 1 AND 12", name="padding_range"),
        CheckConstraint(
            "last_allocated IS NULL OR last_allocated < next_number",
            name="last_allocated_before_next",
        ),
    )

    legal_entity_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("legal_entity.id"), nullable=False
    )
    code: Mapped[str] = mapped_column(String(20), nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    prefix: Mapped[str] = mapped_column(
        String(10), nullable=False, default="", server_default=text("''")
    )
    padding: Mapped[int] = mapped_column(
        SmallInteger, nullable=False, default=6, server_default=text("6")
    )
    next_number: Mapped[int] = mapped_column(
        BigInteger, nullable=False, default=1, server_default=text("1")
    )
    last_allocated: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # ADR-005 : continue = aucun trou (numero attribue dans la transaction de validation).
    is_continuous: Mapped[bool] = _bool(True)
    is_active: Mapped[bool] = _bool(True)

    legal_entity: Mapped[LegalEntity] = relationship()


class Ledger(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "ledger"
    __table_args__ = (
        UniqueConstraint("legal_entity_id", name="uq_ledger_legal_entity_id"),
        # MATCH SIMPLE : non verifiee tant que journal_sequence_id est NULL.
        ForeignKeyConstraint(
            ["journal_sequence_id", "legal_entity_id"],
            ["number_sequence.id", "number_sequence.legal_entity_id"],
            name="fk_ledger_journal_sequence_entity",
        ),
    )

    legal_entity_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("legal_entity.id"), nullable=False
    )
    chart_of_accounts_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("chart_of_accounts.id"),
        nullable=False,
        index=True,
    )
    fiscal_calendar_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("fiscal_calendar.id"),
        nullable=False,
        index=True,
    )
    journal_sequence_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True, index=True
    )

    legal_entity: Mapped[LegalEntity] = relationship()
    chart_of_accounts: Mapped[ChartOfAccounts] = relationship()
    fiscal_calendar: Mapped[FiscalCalendar] = relationship()
    # primaryjoin sur l'id seul : evite de copier legal_entity_id (deja gere par legal_entity).
    journal_sequence: Mapped[NumberSequence | None] = relationship(
        primaryjoin="Ledger.journal_sequence_id == NumberSequence.id",
        foreign_keys=[journal_sequence_id],
    )


class JournalName(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "journal_name"
    __table_args__ = (
        UniqueConstraint("legal_entity_id", "code", name="uq_journal_name_entity_code"),
        # Cible des FK composites (journal_header) : meme entite garantie en base (RG-09).
        UniqueConstraint("id", "legal_entity_id", name="uq_journal_name_id_entity"),
        CheckConstraint("journal_type IN ('GENERAL')", name="journal_type_values"),
        ForeignKeyConstraint(
            ["voucher_sequence_id", "legal_entity_id"],
            ["number_sequence.id", "number_sequence.legal_entity_id"],
            name="fk_journal_name_voucher_sequence_entity",
        ),
    )

    legal_entity_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("legal_entity.id"), nullable=False, index=True
    )
    code: Mapped[str] = mapped_column(String(10), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    journal_type: Mapped[str] = mapped_column(
        String(20), nullable=False, default="GENERAL", server_default=text("'GENERAL'")
    )
    voucher_sequence_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), nullable=False, index=True
    )
    is_active: Mapped[bool] = _bool(True)

    legal_entity: Mapped[LegalEntity] = relationship()
    voucher_sequence: Mapped[NumberSequence] = relationship(
        primaryjoin="JournalName.voucher_sequence_id == NumberSequence.id",
        foreign_keys=[voucher_sequence_id],
    )


class FinancialDimension(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "financial_dimension"
    __table_args__ = (
        UniqueConstraint("code", name="uq_financial_dimension_code"),
        UniqueConstraint("display_order", name="uq_financial_dimension_display_order"),
        CheckConstraint("display_order BETWEEN 1 AND 6", name="display_order_range"),
    )

    code: Mapped[str] = mapped_column(String(30), nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    display_order: Mapped[int] = mapped_column(SmallInteger, nullable=False)


class DimensionValue(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "dimension_value"
    __table_args__ = (
        UniqueConstraint("dimension_id", "value", name="uq_dimension_value_dimension_value"),
        CheckConstraint("derived_value_id <> id", name="not_self_derived"),
        Index(
            "uq_dimension_value_one_default",
            "dimension_id",
            unique=True,
            postgresql_where=text("is_default"),
        ),
    )

    dimension_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("financial_dimension.id"), nullable=False
    )
    value: Mapped[str] = mapped_column(String(20), nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    is_active: Mapped[bool] = _bool(True)
    is_header: Mapped[bool] = _bool(False)
    derived_value_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("dimension_value.id"),
        nullable=True,
        index=True,
    )
    is_default: Mapped[bool] = _bool(False)
    attributes: Mapped[dict] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )

    dimension: Mapped[FinancialDimension] = relationship()
    derived_value: Mapped["DimensionValue | None"] = relationship(
        remote_side="DimensionValue.id"
    )
    # Lecture seule : les ecritures passent par DimensionValueLegalEntity.
    legal_entities: Mapped[list[LegalEntity]] = relationship(
        secondary="dimension_value_legal_entity", viewonly=True
    )


class DimensionValueLegalEntity(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "dimension_value_legal_entity"
    __table_args__ = (
        UniqueConstraint(
            "dimension_value_id",
            "legal_entity_id",
            name="uq_dimension_value_legal_entity_pair",
        ),
    )

    dimension_value_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("dimension_value.id"), nullable=False
    )
    legal_entity_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("legal_entity.id"), nullable=False, index=True
    )

    dimension_value: Mapped[DimensionValue] = relationship()
    legal_entity: Mapped[LegalEntity] = relationship()


class AccountDimensionRule(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "account_dimension_rule"
    __table_args__ = (
        UniqueConstraint(
            "main_account_id", "dimension_id", name="uq_account_dimension_rule_account_dimension"
        ),
        CheckConstraint(
            "rule IN ('REQUIRED', 'OPTIONAL', 'FORBIDDEN', 'FIXED', 'REQUIRED_EXCLUDING', "
            "'DERIVED', 'DERIVED_FROM_TYPE_MISSION')",
            name="rule_values",
        ),
        CheckConstraint(
            "(rule IN ('FIXED', 'REQUIRED_EXCLUDING', 'DERIVED') AND value_id IS NOT NULL) "
            "OR (rule NOT IN ('FIXED', 'REQUIRED_EXCLUDING', 'DERIVED') AND value_id IS NULL)",
            name="value_by_rule",
        ),
        # ADR-004 : valeur par defaut et modifiabilite, parametrables par compte.
        CheckConstraint(
            "default_value_id IS NULL OR rule IN ('REQUIRED', 'OPTIONAL', 'REQUIRED_EXCLUDING')",
            name="default_by_rule",
        ),
        CheckConstraint(
            "NOT (is_editable AND rule IN ('FIXED', 'DERIVED_FROM_TYPE_MISSION'))",
            name="editable_by_rule",
        ),
        CheckConstraint(
            "NOT (rule = 'REQUIRED_EXCLUDING' AND default_value_id = value_id)",
            name="default_not_excluded",
        ),
    )

    main_account_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("main_account.id"), nullable=False
    )
    dimension_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("financial_dimension.id"), nullable=False, index=True
    )
    rule: Mapped[str] = mapped_column(Text, nullable=False)
    value_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("dimension_value.id"), nullable=True, index=True
    )

    default_value_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("dimension_value.id"), nullable=True, index=True
    )
    # Pas de defaut Python : le service fixe la valeur selon la regle (ADR-004 decision 2).
    is_editable: Mapped[bool] = mapped_column(Boolean, nullable=False)

    main_account: Mapped[MainAccount] = relationship()
    dimension: Mapped[FinancialDimension] = relationship()
    value: Mapped[DimensionValue | None] = relationship(foreign_keys=[value_id])
    default_value: Mapped[DimensionValue | None] = relationship(foreign_keys=[default_value_id])


class DimensionCombination(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Combinaison validee compte + valeurs de dimensions (immuable une fois creee)."""

    __tablename__ = "dimension_combination"
    __table_args__ = (
        # Une combinaison appartient a son compte (deux plans peuvent partager un numero).
        UniqueConstraint(
            "main_account_id", "display_value",
            name="uq_dimension_combination_account_display_value",
        ),
        # Cible de la FK composite de journal_line : combinaison portant sur le meme compte.
        UniqueConstraint("id", "main_account_id", name="uq_dimension_combination_id_account"),
        # 7 segments (compte + 6 dimensions), axe absent = segment vide.
        CheckConstraint(
            "display_value ~ '^[0-9]{6}(-[A-Z0-9_]*){6}$'",
            name="display_value_format",
        ),
    )

    main_account_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("main_account.id"),
        nullable=False,
        index=True,
    )
    display_value: Mapped[str] = mapped_column(String(200), nullable=False)

    main_account: Mapped[MainAccount] = relationship()
    # Sans ordre garanti : le service trie selon FinancialDimension.display_order.
    values: Mapped[list["DimensionCombinationValue"]] = relationship(
        back_populates="combination"
    )


class DimensionCombinationValue(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "dimension_combination_value"
    __table_args__ = (
        UniqueConstraint(
            "combination_id",
            "dimension_id",
            name="uq_dimension_combination_value_combination_dimension",
        ),
    )

    combination_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("dimension_combination.id"), nullable=False
    )
    dimension_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("financial_dimension.id"), nullable=False, index=True
    )
    dimension_value_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("dimension_value.id"), nullable=False, index=True
    )

    combination: Mapped[DimensionCombination] = relationship(back_populates="values")
    dimension: Mapped[FinancialDimension] = relationship()
    dimension_value: Mapped[DimensionValue] = relationship()


class JournalHeader(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """En-tete de journal en saisie (brouillon) ; POSTED reserve a T-010."""

    __tablename__ = "journal_header"
    __table_args__ = (
        UniqueConstraint("legal_entity_id", "journal_number", name="uq_journal_header_entity_number"),
        CheckConstraint("status IN ('DRAFT', 'POSTED')", name="status_values"),
        CheckConstraint("(status = 'POSTED') = (posted_at IS NOT NULL)", name="posted_at_iff_posted"),
        ForeignKeyConstraint(
            ["journal_name_id", "legal_entity_id"],
            ["journal_name.id", "journal_name.legal_entity_id"],
            name="fk_journal_header_journal_name_entity",
        ),
    )

    legal_entity_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("legal_entity.id"), nullable=False, index=True
    )
    journal_name_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), nullable=False, index=True
    )
    journal_number: Mapped[str] = mapped_column(String(30), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        String(10), nullable=False, default="DRAFT", server_default=text("'DRAFT'")
    )
    posted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    legal_entity: Mapped[LegalEntity] = relationship()
    journal_name: Mapped[JournalName] = relationship(
        primaryjoin="JournalHeader.journal_name_id == JournalName.id",
        foreign_keys=[journal_name_id],
    )
    lines: Mapped[list["JournalLine"]] = relationship(
        back_populates="header", order_by="JournalLine.line_number"
    )


class JournalLine(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "journal_line"
    __table_args__ = (
        UniqueConstraint("header_id", "line_number", name="uq_journal_line_header_line"),
        CheckConstraint("line_number >= 1", name="line_number_positive"),
        # RG-02 : soit un debit, soit un credit, strictement positif.
        CheckConstraint(
            "(debit IS NOT NULL AND debit > 0 AND credit IS NULL) "
            "OR (credit IS NOT NULL AND credit > 0 AND debit IS NULL)",
            name="debit_xor_credit_positive",
        ),
        CheckConstraint("quantity IS NULL OR quantity >= 0", name="quantity_non_negative"),
        CheckConstraint(
            "reversal_date IS NULL OR reversal_date > accounting_date",
            name="reversal_after_accounting",
        ),
        # La combinaison porte sur le meme compte que la ligne.
        ForeignKeyConstraint(
            ["dimension_combination_id", "main_account_id"],
            ["dimension_combination.id", "dimension_combination.main_account_id"],
            name="fk_journal_line_combination_account",
        ),
        Index("ix_journal_line_accounting_date", "accounting_date"),
    )

    header_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("journal_header.id"), nullable=False, index=True
    )
    line_number: Mapped[int] = mapped_column(Integer, nullable=False)
    accounting_date: Mapped[date] = mapped_column(Date, nullable=False)
    # Regroupement provisoire ; le numero de piece definitif est attribue a la validation (T-010).
    voucher_group: Mapped[str | None] = mapped_column(String(20), nullable=True)
    main_account_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("main_account.id"), nullable=False, index=True
    )
    dimension_combination_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), nullable=False, index=True
    )
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    transaction_currency_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("currency.id"), nullable=False, index=True
    )
    debit: Mapped[Decimal | None] = mapped_column(Amount, nullable=True)
    credit: Mapped[Decimal | None] = mapped_column(Amount, nullable=True)
    reversal_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    proj_id: Mapped[str | None] = mapped_column(String(20), nullable=True)
    worker: Mapped[str | None] = mapped_column(String(20), nullable=True)
    quantity: Mapped[Decimal | None] = mapped_column(Amount, nullable=True)

    header: Mapped[JournalHeader] = relationship(back_populates="lines")
    main_account: Mapped[MainAccount] = relationship(foreign_keys=[main_account_id])
    combination: Mapped[DimensionCombination] = relationship(
        primaryjoin="JournalLine.dimension_combination_id == DimensionCombination.id",
        foreign_keys=[dimension_combination_id],
    )
    transaction_currency: Mapped[Currency] = relationship()


class GeneralJournalEntry(UUIDPrimaryKeyMixin, Base):
    """Piece comptable validee (immuable : RG-07, triggers en base)."""

    __tablename__ = "general_journal_entry"
    __table_args__ = (
        UniqueConstraint("legal_entity_id", "voucher", name="uq_general_journal_entry_entity_voucher"),
        # Une piece ne peut etre contre-passee qu'une fois (RG-07).
        UniqueConstraint("reversed_entry_id", name="uq_general_journal_entry_reversed_entry"),
        CheckConstraint("reversed_entry_id <> id", name="not_self_reversed"),
        ForeignKeyConstraint(
            ["journal_name_id", "legal_entity_id"],
            ["journal_name.id", "journal_name.legal_entity_id"],
            name="fk_general_journal_entry_journal_name_entity",
        ),
        Index("ix_general_journal_entry_entity_date", "legal_entity_id", "accounting_date"),
    )

    legal_entity_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("legal_entity.id"), nullable=False
    )
    voucher: Mapped[str] = mapped_column(String(30), nullable=False)
    accounting_date: Mapped[date] = mapped_column(Date, nullable=False)
    fiscal_period_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("fiscal_period.id"), nullable=False, index=True
    )
    journal_header_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("journal_header.id"), nullable=False, index=True
    )
    journal_name_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), nullable=False, index=True
    )
    transaction_type: Mapped[str] = mapped_column(String(20), nullable=False)
    posted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    reversed_entry_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("general_journal_entry.id"), nullable=True
    )
    reversal_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, server_default=func.now(), nullable=False
    )

    legal_entity: Mapped[LegalEntity] = relationship()
    fiscal_period: Mapped[FiscalPeriod] = relationship()
    journal_header: Mapped[JournalHeader] = relationship()
    journal_name: Mapped[JournalName] = relationship(
        primaryjoin="GeneralJournalEntry.journal_name_id == JournalName.id",
        foreign_keys=[journal_name_id],
    )
    reversed_entry: Mapped["GeneralJournalEntry | None"] = relationship(
        remote_side="GeneralJournalEntry.id", foreign_keys=[reversed_entry_id]
    )
    lines: Mapped[list["GeneralJournalAccountEntry"]] = relationship(
        back_populates="entry", order_by="GeneralJournalAccountEntry.line_number"
    )


class GeneralJournalAccountEntry(UUIDPrimaryKeyMixin, Base):
    """Ligne d'ecriture validee : montants signes, debit positif, credit negatif."""

    __tablename__ = "general_journal_account_entry"
    __table_args__ = (
        UniqueConstraint("entry_id", "line_number", name="uq_general_journal_account_entry_line"),
        CheckConstraint("line_number >= 1", name="line_number_positive"),
        CheckConstraint(
            "transaction_amount <> 0 AND accounting_amount <> 0 "
            "AND sign(transaction_amount) = sign(accounting_amount)",
            name="amounts_nonzero_same_sign",
        ),
        CheckConstraint("exchange_rate > 0", name="exchange_rate_positive"),
        CheckConstraint("quantity IS NULL OR quantity >= 0", name="quantity_non_negative"),
        ForeignKeyConstraint(
            ["dimension_combination_id", "main_account_id"],
            ["dimension_combination.id", "dimension_combination.main_account_id"],
            name="fk_general_journal_account_entry_combination_account",
        ),
    )

    entry_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("general_journal_entry.id"), nullable=False, index=True
    )
    line_number: Mapped[int] = mapped_column(Integer, nullable=False)
    journal_line_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("journal_line.id"), nullable=False, index=True
    )
    main_account_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("main_account.id"), nullable=False, index=True
    )
    dimension_combination_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), nullable=False, index=True
    )
    text: Mapped[str | None] = mapped_column(Text, nullable=True)
    transaction_currency_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("currency.id"), nullable=False, index=True
    )
    transaction_amount: Mapped[Decimal] = mapped_column(Amount, nullable=False)
    accounting_amount: Mapped[Decimal] = mapped_column(Amount, nullable=False)
    exchange_rate: Mapped[Decimal] = mapped_column(Rate, nullable=False)
    is_statistical: Mapped[bool] = _bool(False)
    proj_id: Mapped[str | None] = mapped_column(String(20), nullable=True)
    worker: Mapped[str | None] = mapped_column(String(20), nullable=True)
    quantity: Mapped[Decimal | None] = mapped_column(Amount, nullable=True)
    reversal_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, server_default=func.now(), nullable=False
    )

    entry: Mapped[GeneralJournalEntry] = relationship(back_populates="lines")
    journal_line: Mapped[JournalLine] = relationship()
    main_account: Mapped[MainAccount] = relationship(foreign_keys=[main_account_id])
    combination: Mapped[DimensionCombination] = relationship(
        primaryjoin="GeneralJournalAccountEntry.dimension_combination_id == DimensionCombination.id",
        foreign_keys=[dimension_combination_id],
    )
    transaction_currency: Mapped[Currency] = relationship()
