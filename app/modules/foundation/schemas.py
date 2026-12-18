from datetime import date
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, field_serializer

RATE_DECIMALS = 10
_RATE_QUANTUM = Decimal(1).scaleb(-RATE_DECIMALS)


def format_rate(rate: Decimal) -> str:
    """Rates are serialised as fixed 10-decimal strings, e.g. "0.9350000000"."""
    return format(rate.quantize(_RATE_QUANTUM), "f")


class CurrencyCreate(BaseModel):
    code: str
    name: str
    decimals: int = 2


class CurrencyPatch(BaseModel):
    """Only `name` is modifiable; `decimals` is declared so it can be refused (REF-INVALID)."""

    name: str | None = None
    decimals: int | None = None


class CurrencyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    code: str
    name: str
    decimals: int


class ExchangeRateCreate(BaseModel):
    from_currency: str
    to_currency: str
    rate_type: str = "DEFAULT"
    valid_from: date
    rate: Decimal


class ExchangeRateOut(BaseModel):
    from_currency: str
    to_currency: str
    rate_type: str
    valid_from: date
    rate: Decimal

    @field_serializer("rate")
    def _ser_rate(self, v: Decimal) -> str:
        return format_rate(v)


class RateLookupOut(BaseModel):
    from_currency: str
    to_currency: str
    rate_type: str
    on_date: date
    rate: Decimal

    @field_serializer("rate")
    def _ser_rate(self, v: Decimal) -> str:
        return format_rate(v)


class LegalEntityCreate(BaseModel):
    code: str
    name: str
    country_code: str
    accounting_currency: str
    is_active: bool = True


class LegalEntityPatch(BaseModel):
    """`accounting_currency` is declared only so it can be refused (REF-INVALID): immutable."""

    name: str | None = None
    country_code: str | None = None
    is_active: bool | None = None
    accounting_currency: str | None = None


class LegalEntityOut(BaseModel):
    code: str
    name: str
    country_code: str
    accounting_currency: str
    is_active: bool
