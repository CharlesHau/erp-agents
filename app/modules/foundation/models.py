import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import (
    CHAR,
    Boolean,
    CheckConstraint,
    Date,
    ForeignKey,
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
