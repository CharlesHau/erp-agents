import re
import calendar as _calendar
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import BusinessRuleViolation
from app.core.money import round_amount
from app.modules.foundation.models import (
    Currency,
    ExchangeRate,
    FiscalCalendar,
    FiscalPeriod,
    FiscalYear,
    LedgerPeriodStatus,
    LegalEntity,
)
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
    session: Session,
    from_currency: str | None = None,
    to_currency: str | None = None,
    rate_type: str | None = None,
) -> list[ExchangeRate]:
    """Taux de change ; tous les filtres sont facultatifs (sans filtre : tous les taux)."""
    stmt = select(ExchangeRate)
    if from_currency is not None:
        src = _require_currency(session, from_currency, "from_currency")
        stmt = stmt.where(ExchangeRate.from_currency_id == src.id)
    if to_currency is not None:
        dst = _require_currency(session, to_currency, "to_currency")
        stmt = stmt.where(ExchangeRate.to_currency_id == dst.id)
    if rate_type is not None:
        stmt = stmt.where(ExchangeRate.rate_type == _normalize_rate_type(rate_type))
    return list(
        session.scalars(
            stmt.order_by(
                ExchangeRate.from_currency_id,
                ExchangeRate.to_currency_id,
                ExchangeRate.valid_from,
                ExchangeRate.rate_type,
            )
        )
    )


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
    # ADR-003 décision 2 : pas de lignes de statut avant la création du ledger.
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


# --- Fiscal calendar (ADR-002) --------------------------------------------

_STATUSES = ("OPEN", "ON_HOLD", "CLOSED")
_MONTHS_FR = (
    "Janvier", "Février", "Mars", "Avril", "Mai", "Juin",
    "Juillet", "Août", "Septembre", "Octobre", "Novembre", "Décembre",
)


def _not_found(message: str, field: str) -> BusinessRuleViolation:
    return BusinessRuleViolation("REF-NOT-FOUND", message, field, status_code=404)


def add_months(d: date, n: int) -> date:
    """`d` shifted by `n` months; the day is capped to the last day of the target month."""
    index = d.year * 12 + (d.month - 1) + n
    year, month = divmod(index, 12)
    month += 1
    day = min(d.day, _calendar.monthrange(year, month)[1])
    return date(year, month, day)


def _normalize_calendar_code(code: str) -> str:
    value = (code or "").strip().upper()
    if not value or len(value) > 20:
        raise _invalid("Le code calendrier doit comporter 1 à 20 caractères.", "code")
    return value


def _normalize_status(status: str) -> str:
    value = (status or "").strip().upper()
    if value not in _STATUSES:
        raise _invalid(
            f"Statut inconnu : {status!r} (attendu : OPEN, ON_HOLD ou CLOSED).", "status"
        )
    return value


def create_fiscal_calendar(session: Session, code: str, name: str) -> FiscalCalendar:
    code = _normalize_calendar_code(code)
    if not name or not name.strip():
        raise _invalid("Le libellé est obligatoire.", "name")
    dup_msg = f"Le calendrier {code} existe déjà."
    if _find_calendar(session, code):
        raise _duplicate(dup_msg)
    cal = FiscalCalendar(code=code, name=name.strip())
    try:
        with session.begin_nested():
            session.add(cal)
    except IntegrityError:
        raise _duplicate(dup_msg) from None
    return cal


def _find_calendar(session: Session, code: str) -> FiscalCalendar | None:
    return session.scalar(select(FiscalCalendar).where(FiscalCalendar.code == code))


def list_fiscal_calendars(session: Session) -> list[FiscalCalendar]:
    return list(session.scalars(select(FiscalCalendar).order_by(FiscalCalendar.code)))


def read_fiscal_calendar(session: Session, code: str) -> FiscalCalendar:
    cal = _find_calendar(session, (code or "").strip().upper())
    if cal is None:
        raise _not_found(f"Calendrier {code} introuvable.", "calendar")
    return cal


def _generate_periods(start: date, end: date) -> list[dict]:
    periods = [
        dict(number=0, name="Ouverture", period_type="OPENING", start_date=start, end_date=start)
    ]
    for k in range(1, 13):
        p_start = add_months(start, k - 1)
        p_end = add_months(start, k) - timedelta(days=1)
        periods.append(
            dict(
                number=k,
                name=f"{_MONTHS_FR[p_start.month - 1]} {p_start.year}",
                period_type="OPERATING",
                start_date=p_start,
                end_date=p_end,
            )
        )
    periods.append(
        dict(number=13, name="Clôture", period_type="CLOSING", start_date=end, end_date=end)
    )
    return periods


def create_fiscal_year(
    session: Session,
    calendar_code: str,
    start_date: date,
    name: str | None = None,
    initial_status: str = "OPEN",
) -> FiscalYear:
    cal = read_fiscal_calendar(session, calendar_code)
    # Verrou sur le calendrier : deux créations d'exercice concurrentes ne peuvent pas
    # passer le contrôle de contiguïté en même temps (revue T-004, réserve 3).
    session.refresh(cal, with_for_update=True)
    if start_date.day != 1:
        # ADR-002 décision 1 bis (validée par Charles le 18/12/2026) : périodes mensuelles
        # régulières, calées sur les mois civils.
        raise _invalid("Un exercice doit commencer le 1er d'un mois.", "start_date")
    status = _normalize_status(initial_status)
    end_date = add_months(start_date, 12) - timedelta(days=1)
    default_name = (
        str(start_date.year)
        if start_date.year == end_date.year
        else f"{start_date.year}-{end_date.year}"
    )
    name = (name or "").strip() or default_name
    if len(name) > 20:
        raise _invalid("Le nom de l'exercice est limité à 20 caractères.", "name")
    dup_msg = f"L'exercice {name} existe déjà dans le calendrier {cal.code}."
    if session.scalar(
        select(FiscalYear.id).where(
            FiscalYear.fiscal_calendar_id == cal.id, FiscalYear.name == name
        )
    ):
        raise _duplicate(dup_msg)

    first_start = session.scalar(
        select(FiscalYear.start_date)
        .where(FiscalYear.fiscal_calendar_id == cal.id)
        .order_by(FiscalYear.start_date)
        .limit(1)
    )
    if first_start is not None:
        last_end = session.scalar(
            select(FiscalYear.end_date)
            .where(FiscalYear.fiscal_calendar_id == cal.id)
            .order_by(FiscalYear.end_date.desc())
            .limit(1)
        )
        if start_date != last_end + timedelta(days=1) and end_date != first_start - timedelta(
            days=1
        ):
            raise _invalid(
                "L'exercice doit commencer le "
                f"{(last_end + timedelta(days=1)).isoformat()} ou finir le "
                f"{(first_start - timedelta(days=1)).isoformat()} "
                "(exercices contigus, sans trou ni chevauchement).",
                "start_date",
            )

    year = FiscalYear(
        fiscal_calendar_id=cal.id, name=name, start_date=start_date, end_date=end_date
    )
    try:
        with session.begin_nested():
            session.add(year)
            session.flush()
            periods = [
                FiscalPeriod(fiscal_year_id=year.id, **p)
                for p in _generate_periods(start_date, end_date)
            ]
            session.add_all(periods)
            session.flush()
            # ADR-003 : seules les entités dont le ledger utilise ce calendrier. Import local
            # pour que foundation ne dépende pas de ledger au chargement du module.
            from app.modules.ledger.models import Ledger

            entity_ids = session.scalars(
                select(Ledger.legal_entity_id).where(Ledger.fiscal_calendar_id == cal.id)
            ).all()
            session.add_all(
                LedgerPeriodStatus(
                    legal_entity_id=eid, fiscal_period_id=p.id, status=status
                )
                for eid in entity_ids
                for p in periods
            )
    except IntegrityError:
        raise _duplicate(dup_msg) from None
    year.calendar = cal
    year.periods = periods
    return year


def create_period_statuses(
    session: Session, legal_entity_id, fiscal_calendar_id, status: str
) -> int:
    """Lignes de statut de l'entité pour toutes les périodes du calendrier (ADR-003).

    Appelée par le service de création du ledger (ledger -> foundation) ; le calendrier est
    reçu en paramètre, foundation n'a donc pas besoin de connaître ledger.
    """
    status = _normalize_status(status)
    period_ids = session.scalars(
        select(FiscalPeriod.id)
        .join(FiscalYear, FiscalPeriod.fiscal_year_id == FiscalYear.id)
        .where(FiscalYear.fiscal_calendar_id == fiscal_calendar_id)
    ).all()
    session.add_all(
        LedgerPeriodStatus(legal_entity_id=legal_entity_id, fiscal_period_id=pid, status=status)
        for pid in period_ids
    )
    session.flush()
    return len(period_ids)


def list_fiscal_years(session: Session, calendar_code: str) -> list[FiscalYear]:
    cal = read_fiscal_calendar(session, calendar_code)
    return list(
        session.scalars(
            select(FiscalYear)
            .where(FiscalYear.fiscal_calendar_id == cal.id)
            .order_by(FiscalYear.start_date)
        )
    )


def read_fiscal_year(session: Session, calendar_code: str, year_name: str) -> FiscalYear:
    cal = read_fiscal_calendar(session, calendar_code)
    year = session.scalar(
        select(FiscalYear).where(
            FiscalYear.fiscal_calendar_id == cal.id, FiscalYear.name == (year_name or "").strip()
        )
    )
    if year is None:
        raise _not_found(f"Exercice {year_name} introuvable dans {cal.code}.", "year")
    return year


def list_period_statuses(
    session: Session,
    entity_code: str,
    calendar_code: str | None = None,
    year_name: str | None = None,
) -> list[LedgerPeriodStatus]:
    entity = read_legal_entity(session, entity_code)
    stmt = (
        select(LedgerPeriodStatus)
        .join(FiscalPeriod, LedgerPeriodStatus.fiscal_period_id == FiscalPeriod.id)
        .join(FiscalYear, FiscalPeriod.fiscal_year_id == FiscalYear.id)
        .where(LedgerPeriodStatus.legal_entity_id == entity.id)
    )
    if calendar_code is not None:
        cal = read_fiscal_calendar(session, calendar_code)
        stmt = stmt.where(FiscalYear.fiscal_calendar_id == cal.id)
        if year_name is not None:
            year = read_fiscal_year(session, cal.code, year_name)
            stmt = stmt.where(FiscalYear.id == year.id)
    elif year_name is not None:
        raise _invalid("Le paramètre year requiert le paramètre calendar.", "calendar")
    stmt = stmt.order_by(FiscalPeriod.start_date, FiscalPeriod.number)
    return list(session.scalars(stmt))


def set_period_status(
    session: Session,
    entity_code: str,
    calendar_code: str,
    year_name: str,
    number: int,
    status: str,
) -> LedgerPeriodStatus:
    entity = read_legal_entity(session, entity_code)
    year = read_fiscal_year(session, calendar_code, year_name)
    new_status = _normalize_status(status)
    row = session.scalar(
        select(LedgerPeriodStatus)
        .join(FiscalPeriod, LedgerPeriodStatus.fiscal_period_id == FiscalPeriod.id)
        .where(
            LedgerPeriodStatus.legal_entity_id == entity.id,
            FiscalPeriod.fiscal_year_id == year.id,
            FiscalPeriod.number == number,
        )
    )
    if row is None:
        raise _not_found(
            f"Période {number} introuvable pour l'exercice {year.name} et l'entité {entity.code}.",
            "period_number",
        )
    row.status = new_status
    session.flush()
    return row


def get_open_period(session: Session, entity_code: str, accounting_date: date) -> FiscalPeriod:
    """RG-03 / RG-12: the OPERATING period containing the date, which must be OPEN."""
    entity = get_legal_entity(session, entity_code)
    from app.modules.ledger.models import Ledger  # import local : évite la dépendance circulaire

    calendar_id = session.scalar(
        select(Ledger.fiscal_calendar_id).where(Ledger.legal_entity_id == entity.id)
    )
    if calendar_id is None:
        raise BusinessRuleViolation(
            "RG-03",
            f"L'entité {entity.code} n'a aucun paramétrage comptable (ledger) : "
            "comptabilisation impossible.",
            "legal_entity",
        )
    rows = session.execute(
        select(LedgerPeriodStatus.status, FiscalPeriod, FiscalYear.name)
        .join(FiscalPeriod, LedgerPeriodStatus.fiscal_period_id == FiscalPeriod.id)
        .join(FiscalYear, FiscalPeriod.fiscal_year_id == FiscalYear.id)
        .where(
            LedgerPeriodStatus.legal_entity_id == entity.id,
            FiscalYear.fiscal_calendar_id == calendar_id,
            FiscalPeriod.period_type == "OPERATING",
            FiscalPeriod.start_date <= accounting_date,
            FiscalPeriod.end_date >= accounting_date,
        )
        .order_by(FiscalPeriod.start_date, FiscalPeriod.number)
    ).all()
    if not rows:
        raise BusinessRuleViolation(
            "RG-03",
            f"Le {accounting_date.isoformat()} n'appartient à aucune période d'exploitation "
            f"de l'entité {entity.code}.",
            "accounting_date",
        )
    for status, period, _year_name in rows:
        if status == "OPEN":
            return period
    status, period, year_name = rows[0]
    raise BusinessRuleViolation(
        "RG-12",
        f"La période {period.number} ({period.name}) de l'exercice {year_name} est au statut "
        f"{status} pour l'entité {entity.code} : comptabilisation impossible.",
        "accounting_date",
    )
