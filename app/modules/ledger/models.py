import uuid

from sqlalchemy import (
    CHAR,
    Boolean,
    CheckConstraint,
    ForeignKey,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base
from app.core.models import TimestampMixin, UUIDPrimaryKeyMixin
from app.modules.foundation.models import FiscalCalendar, LegalEntity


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


class Ledger(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "ledger"
    __table_args__ = (UniqueConstraint("legal_entity_id", name="uq_ledger_legal_entity_id"),)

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

    legal_entity: Mapped[LegalEntity] = relationship()
    chart_of_accounts: Mapped[ChartOfAccounts] = relationship()
    fiscal_calendar: Mapped[FiscalCalendar] = relationship()
