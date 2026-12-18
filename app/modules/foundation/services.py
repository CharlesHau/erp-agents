import re
from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import BusinessRuleViolation
from app.core.money import round_amount
from app.modules.foundation.models import Currency, ExchangeRate, LegalEntity
from app.modules.foundation.schemas import RATE_DECIMALS

_CODE_RE = re.compile(r"^[A-Z]{3}$")
_MAX_RATE = Decimal(10) ** 10  # Numeric(20, 10): 10 integer digits


def _invalid(message: str, field: str | None = None) -> BusinessRuleViolation:
    return BusinessRuleViolation("REF-INVALID", message, field, status_code=422)


def _duplicate(message: str) -> BusinessRuleViolation:
    return BusinessRuleViolation("REF-DUPLICATE", message, status_code=409)


def normalize_code(code: str, field: str = "code") -> str:
    value = (code or "").strip().upper()
    if not _CODE_RE.fullmatch(value):
        raise _invalid("Le code devise doit comporter exactement 3 lettres A-Z.", field)
    return value


# --- Currencies -----------------------------------------------------------

def _find_currency(session: Session, code: str) -> Currency | None:
    return session.scalar(select(Currency).where(Currency.code == code))


def create_currency(session: Session, code: str, name: str, decimals: int = 2) -> Currency:
    code = normalize_code(code)
    if not 0 <= decimals <= 6:
        raise _invalid("Les décimales doivent être comprises entre 0 et 6.", "decimals")
    if not name or not name.strip():
        raise _invalid("Le libellé est obligatoire.", "name")
    if _find_currency(session, code):
        raise _duplicate(f"La devise {code} existe déjà.")
    currency = Currency(code=code, name=name.strip(), decimals=decimals)
    try:
        with session.begin_nested():
            session.add(currency)
    except IntegrityError:
        raise _duplicate(f"La devise {code} existe déjà.") from None
    return currency


def list_currencies(session: Session) -> list[Currency]:
    return list(session.scalars(select(Currency).order_by(Currency.code)))


def get_currency(session: Session, code: str) -> Currency:
    currency = _find_currency(session, (code or "").strip().upper())
    if currency is None:
        raise BusinessRuleViolation(
            "REF-NOT-FOUND", f"Devise {code} introuvable.", "code", status_code=404
        )
    return currency


def update_currency(
    session: Session, code: str, name: str | None, decimals: int | None = None
) -> Currency:
    currency = get_currency(session, code)
    if decimals is not None:
        raise _invalid("Les décimales d'une devise ne sont pas modifiables.", "decimals")
    if name is not None:
        if not name.strip():
            raise _invalid("Le libellé est obligatoire.", "name")
        currency.name = name.strip()
        session.flush()
    return currency


# --- Exchange rates -------------------------------------------------------

def _require_currency(session: Session, code: str, field: str) -> Currency:
    code = normalize_code(code, field)
    currency = _find_currency(session, code)
    if currency is None:
        raise BusinessRuleViolation(
            "REF-UNKNOWN", f"Devise {code} inconnue.", field, status_code=422
        )
    return currency


def _normalize_rate_type(rate_type: str) -> str:
    value = (rate_type or "").strip().upper()
    if not value or len(value) > 20:
        raise _invalid("Le type de taux doit comporter 1 à 20 caractères.", "rate_type")
    return value


def create_exchange_rate(
    session: Session,
    from_currency: str,
    to_currency: str,
    valid_from: date,
    rate: Decimal,
    rate_type: str = "DEFAULT",
) -> ExchangeRate:
    if isinstance(rate, float):
        raise TypeError("rate must be Decimal, not float")
    rate_type = _normalize_rate_type(rate_type)
    if not rate.is_finite() or rate <= 0:
        raise _invalid("Le taux doit être strictement positif.", "rate")
    if rate != round_amount(rate, RATE_DECIMALS) or rate >= _MAX_RATE:
        raise _invalid(
            f"Le taux est limité à {RATE_DECIMALS} décimales et à 10 chiffres entiers.", "rate"
        )
    from_code = normalize_code(from_currency, "from_currency")
    to_code = normalize_code(to_currency, "to_currency")
    if from_code == to_code:
        raise _invalid("Les devises source et cible doivent différer.", "to_currency")
    src = _require_currency(session, from_code, "from_currency")
    dst = _require_currency(session, to_code, "to_currency")

    dup_msg = (
        f"Un taux {rate_type} {from_code}->{to_code} existe déjà au {valid_from.isoformat()}."
    )
    existing = session.scalar(
        select(ExchangeRate.id).where(
            ExchangeRate.from_currency_id == src.id,
            ExchangeRate.to_currency_id == dst.id,
            ExchangeRate.rate_type == rate_type,
            ExchangeRate.valid_from == valid_from,
        )
    )
    if existing is not None:
        raise _duplicate(dup_msg)
    obj = ExchangeRate(
        from_currency_id=src.id,
        to_currency_id=dst.id,
        rate_type=rate_type,
        valid_from=valid_from,
        rate=rate,
    )
    try:
        with session.begin_nested():
            session.add(obj)
    except IntegrityError:
        raise _duplicate(dup_msg) from None
    obj.from_currency, obj.to_currency = src, dst
    return obj


def list_exchange_rates(
    session: Session, from_currency: str, to_currency: str, rate_type: str | None = None
) -> list[ExchangeRate]:
    src = _require_currency(session, from_currency, "from_currency")
    dst = _require_currency(session, to_currency, "to_currency")
    stmt = select(ExchangeRate).where(
        ExchangeRate.from_currency_id == src.id, ExchangeRate.to_currency_id == dst.id
    )
    if rate_type is not None:
        stmt = stmt.where(ExchangeRate.rate_type == _normalize_rate_type(rate_type))
    return list(session.scalars(stmt.order_by(ExchangeRate.valid_from, ExchangeRate.rate_type)))


def _latest_rate(
    session: Session, src: Currency, dst: Currency, on_date: date, rate_type: str
) -> Decimal | None:
    return session.scalar(
        select(ExchangeRate.rate)
        .where(
            ExchangeRate.from_currency_id == src.id,
            ExchangeRate.to_currency_id == dst.id,
            ExchangeRate.rate_type == rate_type,
            ExchangeRate.valid_from <= on_date,
        )
        .order_by(ExchangeRate.valid_from.desc())
        .limit(1)
    )


def get_rate(
    session: Session,
    from_currency: str,
    to_currency: str,
    on_date: date,
    rate_type: str = "DEFAULT",
) -> Decimal:
    """Rate applicable on `on_date` (RG-05): identity, then direct, then inverse, else reject."""
    src = _require_currency(session, from_currency, "from_currency")
    dst = _require_currency(session, to_currency, "to_currency")
    if src.id == dst.id:
        return Decimal("1")
    rate_type = _normalize_rate_type(rate_type)
    direct = _latest_rate(session, src, dst, on_date, rate_type)
    if direct is not None:
        return direct
    inverse = _latest_rate(session, dst, src, on_date, rate_type)
    if inverse is not None:
        return round_amount(Decimal(1) / inverse, RATE_DECIMALS)
    raise BusinessRuleViolation(
        "RG-05",
        f"Aucun taux {rate_type} {src.code}->{dst.code} en vigueur au {on_date.isoformat()}.",
    )


# --- Legal entities -------------------------------------------------------

_ENTITY_CODE_RE = re.compile(r"^[A-Z0-9]{1,4}$")
_COUNTRY_RE = re.compile(r"^[A-Z]{2}$")
_UNSET = object()


def _normalize_entity_code(code: str, field: str = "code") -> str:
    value = (code or "").strip().upper()
    if not _ENTITY_CODE_RE.fullmatch(value):
        raise _invalid("Le code entité doit comporter 1 à 4 caractères A-Z ou 0-9.", field)
    return value


def _normalize_country(country_code: str) -> str:
    value = (country_code or "").strip().upper()
    if not _COUNTRY_RE.fullmatch(value):
        raise _invalid("Le code pays doit comporter exactement 2 lettres A-Z.", "country_code")
    return value


def _normalize_entity_name(name: str) -> str:
    if not name or not name.strip():
        raise _invalid("Le libellé est obligatoire.", "name")
    return name.strip()


def _find_legal_entity(session: Session, code: str) -> LegalEntity | None:
    return session.scalar(select(LegalEntity).where(LegalEntity.code == code))


def create_legal_entity(
    session: Session,
    code: str,
    name: str,
    country_code: str,
    accounting_currency: str,
    is_active: bool = True,
) -> LegalEntity:
    code = _normalize_entity_code(code)
    country_code = _normalize_country(country_code)
    name = _normalize_entity_name(name)
    currency = _require_currency(session, accounting_currency, "accounting_currency")
    dup_msg = f"L'entité {code} existe déjà."
    if _find_legal_entity(session, code):
        raise _duplicate(dup_msg)
    entity = LegalEntity(
        code=code,
        name=name,
        country_code=country_code,
        accounting_currency_id=currency.id,
        is_active=is_active,
    )
    try:
        with session.begin_nested():
            session.add(entity)
    except IntegrityError:
        raise _duplicate(dup_msg) from None
    entity.accounting_currency = currency
    return entity


def list_legal_entities(session: Session, is_active: bool | None = None) -> list[LegalEntity]:
    stmt = select(LegalEntity)
    if is_active is not None:
        stmt = stmt.where(LegalEntity.is_active == is_active)
    return list(session.scalars(stmt.order_by(LegalEntity.code)))


def read_legal_entity(session: Session, code: str) -> LegalEntity:
    """Entity addressed by an URL: absent -> REF-NOT-FOUND (404)."""
    entity = _find_legal_entity(session, (code or "").strip().upper())
    if entity is None:
        raise BusinessRuleViolation(
            "REF-NOT-FOUND", f"Entité {code} introuvable.", "code", status_code=404
        )
    return entity


def get_legal_entity(session: Session, code: str) -> LegalEntity:
    """Entity referenced from a business payload: unknown -> REF-UNKNOWN (422)."""
    value = (code or "").strip().upper()
    entity = _find_legal_entity(session, value)
    if entity is None:
        raise BusinessRuleViolation(
            "REF-UNKNOWN", f"Entité {value} inconnue.", "legal_entity", status_code=422
        )
    return entity


def get_accounting_currency(session: Session, entity_code: str) -> Currency:
    return get_legal_entity(session, entity_code).accounting_currency


def update_legal_entity(
    session: Session,
    code: str,
    name: str | None = None,
    country_code: str | None = None,
    is_active: bool | None = None,
    accounting_currency: object = _UNSET,
) -> LegalEntity:
    entity = read_legal_entity(session, code)
    # Validate everything before mutating anything.
    if accounting_currency is not _UNSET:
        raise _invalid("La devise comptable d'une entité n'est pas modifiable.", "accounting_currency")
    new_name = _normalize_entity_name(name) if name is not None else None
    new_country = _normalize_country(country_code) if country_code is not None else None
    if new_name is not None:
        entity.name = new_name
    if new_country is not None:
        entity.country_code = new_country
    if is_active is not None:
        entity.is_active = is_active
    session.flush()
    return entity
