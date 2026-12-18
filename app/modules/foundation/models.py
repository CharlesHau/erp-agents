import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import (
    CHAR,
    Boolean,
    CheckConstraint,
    Date,
    ForeignKey,
    Index,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base
from app.core.models import TimestampMixin, UUIDPrimaryKeyMixin
from app.core.money import Rate


class Currency(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "currency"
    __table_args__ = (
        UniqueConstraint("code", name="uq_currency_code"),
        CheckConstraint("decimals BETWEEN 0 AND 6", name="decimals_range"),
    )

    code: Mapped[str] = mapped_column(CHAR(3), nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    decimals: Mapped[int] = mapped_column(
        SmallInteger, nullable=False, default=2, server_default=text("2")
    )


class ExchangeRate(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "exchange_rate"
    __table_args__ = (
        UniqueConstraint(
            "from_currency_id",
            "to_currency_id",
            "rate_type",
            "valid_from",
            name="uq_exchange_rate_pair_type_valid_from",
        ),
        CheckConstraint("rate > 0", name="rate_positive"),
        CheckConstraint("from_currency_id <> to_currency_id", name="currencies_differ"),
    )

    from_currency_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("currency.id"), nullable=False
    )
    to_currency_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("currency.id"), nullable=False, index=True
    )
    rate_type: Mapped[str] = mapped_column(
        String(20), nullable=False, default="DEFAULT", server_default="DEFAULT"
    )
    valid_from: Mapped[date] = mapped_column(Date, nullable=False)
    rate: Mapped[Decimal] = mapped_column(Rate, nullable=False)

    from_currency: Mapped[Currency] = relationship(foreign_keys=[from_currency_id])
    to_currency: Mapped[Currency] = relationship(foreign_keys=[to_currency_id])


class LegalEntity(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "legal_entity"
    __table_args__ = (UniqueConstraint("code", name="uq_legal_entity_code"),)

    code: Mapped[str] = mapped_column(String(4), nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    country_code: Mapped[str] = mapped_column(CHAR(2), nullable=False)
    accounting_currency_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("currency.id"), nullable=False, index=True
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )

    accounting_currency: Mapped[Currency] = relationship(
        foreign_keys=[accounting_currency_id]
    )


class FiscalCalendar(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "fiscal_calendar"
    __table_args__ = (UniqueConstraint("code", name="uq_fiscal_calendar_code"),)

    code: Mapped[str] = mapped_column(String(20), nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)

    years: Mapped[list["FiscalYear"]] = relationship(
        back_populates="calendar", order_by="FiscalYear.start_date"
    )


class FiscalYear(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "fiscal_year"
    __table_args__ = (
        UniqueConstraint(
            "fiscal_calendar_id", "name", name="uq_fiscal_year_calendar_name"
        ),
        CheckConstraint("end_date > start_date", name="end_after_start"),
    )

    fiscal_calendar_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("fiscal_calendar.id"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(20), nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)

    calendar: Mapped[FiscalCalendar] = relationship(back_populates="years")
    periods: Mapped[list["FiscalPeriod"]] = relationship(
        back_populates="year", order_by="FiscalPeriod.number"
    )


class FiscalPeriod(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "fiscal_period"
    __table_args__ = (
        UniqueConstraint(
            "fiscal_year_id", "number", name="uq_fiscal_period_year_number"
        ),
        CheckConstraint("end_date >= start_date", name="end_not_before_start"),
        CheckConstraint("number BETWEEN 0 AND 13", name="number_range"),
        CheckConstraint(
            "period_type IN ('OPENING', 'OPERATING', 'CLOSING')",
            name="period_type_values",
        ),
        Index("ix_fiscal_period_dates", "start_date", "end_date"),
    )

    fiscal_year_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("fiscal_year.id"), nullable=False
    )
    number: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    period_type: Mapped[str] = mapped_column(String(10), nullable=False)

    year: Mapped[FiscalYear] = relationship(back_populates="periods")


class LedgerPeriodStatus(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "ledger_period_status"
    __table_args__ = (
        UniqueConstraint(
            "legal_entity_id",
            "fiscal_period_id",
            name="uq_ledger_period_status_entity_period",
        ),
        CheckConstraint(
            "status IN ('OPEN', 'ON_HOLD', 'CLOSED')", name="status_values"
        ),
    )

    legal_entity_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("legal_entity.id"), nullable=False
    )
    fiscal_period_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("fiscal_period.id"),
        nullable=False,
        index=True,
    )
    status: Mapped[str] = mapped_column(String(10), nullable=False)

    legal_entity: Mapped[LegalEntity] = relationship()
    period: Mapped[FiscalPeriod] = relationship()
