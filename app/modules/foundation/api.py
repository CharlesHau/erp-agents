from datetime import date

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.db import get_session
from app.modules.foundation import services
from app.modules.foundation.schemas import (
    CurrencyCreate,
    CurrencyOut,
    CurrencyPatch,
    ExchangeRateCreate,
    ExchangeRateOut,
    FiscalCalendarCreate,
    FiscalCalendarOut,
    FiscalPeriodOut,
    FiscalYearCreate,
    FiscalYearDetailOut,
    FiscalYearOut,
    LegalEntityCreate,
    LegalEntityOut,
    LegalEntityPatch,
    PeriodStatusOut,
    PeriodStatusPatch,
    PostingCheckOut,
    RateLookupOut,
)

router = APIRouter()


def _rate_out(r) -> ExchangeRateOut:
    return ExchangeRateOut(
        from_currency=r.from_currency.code,
        to_currency=r.to_currency.code,
        rate_type=r.rate_type,
        valid_from=r.valid_from,
        rate=r.rate,
    )


def _entity_out(e) -> LegalEntityOut:
    return LegalEntityOut(
        code=e.code,
        name=e.name,
        country_code=e.country_code,
        accounting_currency=e.accounting_currency.code,
        is_active=e.is_active,
    )


@router.post("/currencies", response_model=CurrencyOut, status_code=201, tags=["currencies"])
def create_currency(body: CurrencyCreate, session: Session = Depends(get_session)):
    return services.create_currency(session, body.code, body.name, body.decimals)


@router.get("/currencies", response_model=list[CurrencyOut], tags=["currencies"])
def list_currencies(session: Session = Depends(get_session)):
    return services.list_currencies(session)


@router.get("/currencies/{code}", response_model=CurrencyOut, tags=["currencies"])
def read_currency(code: str, session: Session = Depends(get_session)):
    return services.get_currency(session, code)


@router.patch("/currencies/{code}", response_model=CurrencyOut, tags=["currencies"])
def patch_currency(code: str, body: CurrencyPatch, session: Session = Depends(get_session)):
    return services.update_currency(session, code, body.name, body.decimals)


@router.post(
    "/exchange-rates", response_model=ExchangeRateOut, status_code=201, tags=["exchange-rates"]
)
def create_rate(body: ExchangeRateCreate, session: Session = Depends(get_session)):
    r = services.create_exchange_rate(
        session, body.from_currency, body.to_currency, body.valid_from, body.rate, body.rate_type
    )
    return _rate_out(r)


# Declared before any parametrised route; "/exchange-rates/lookup" is a fixed path.
@router.get("/exchange-rates/lookup", response_model=RateLookupOut, tags=["exchange-rates"])
def lookup_rate(
    from_currency: str,
    to_currency: str,
    on_date: date,
    rate_type: str = "DEFAULT",
    session: Session = Depends(get_session),
):
    rate = services.get_rate(session, from_currency, to_currency, on_date, rate_type)
    return RateLookupOut(
        from_currency=from_currency.strip().upper(),
        to_currency=to_currency.strip().upper(),
        rate_type=rate_type.strip().upper(),
        on_date=on_date,
        rate=rate,
    )


@router.get("/exchange-rates", response_model=list[ExchangeRateOut], tags=["exchange-rates"])
def list_rates(
    from_currency: str | None = None,
    to_currency: str | None = None,
    session: Session = Depends(get_session),
):
    return [
        _rate_out(r) for r in services.list_exchange_rates(session, from_currency, to_currency)
    ]


@router.post(
    "/legal-entities", response_model=LegalEntityOut, status_code=201, tags=["legal-entities"]
)
def create_legal_entity(body: LegalEntityCreate, session: Session = Depends(get_session)):
    return _entity_out(
        services.create_legal_entity(
            session,
            body.code,
            body.name,
            body.country_code,
            body.accounting_currency,
            body.is_active,
        )
    )


@router.get("/legal-entities", response_model=list[LegalEntityOut], tags=["legal-entities"])
def list_legal_entities(is_active: bool | None = None, session: Session = Depends(get_session)):
    return [_entity_out(e) for e in services.list_legal_entities(session, is_active)]


@router.get("/legal-entities/{code}", response_model=LegalEntityOut, tags=["legal-entities"])
def read_legal_entity(code: str, session: Session = Depends(get_session)):
    return _entity_out(services.read_legal_entity(session, code))


@router.patch("/legal-entities/{code}", response_model=LegalEntityOut, tags=["legal-entities"])
def patch_legal_entity(
    code: str, body: LegalEntityPatch, session: Session = Depends(get_session)
):
    kwargs = {}
    if "accounting_currency" in body.model_fields_set:
        kwargs["accounting_currency"] = body.accounting_currency
    return _entity_out(
        services.update_legal_entity(
            session, code, body.name, body.country_code, body.is_active, **kwargs
        )
    )


# --- Fiscal calendar ------------------------------------------------------

def _year_out(y) -> FiscalYearOut:
    return FiscalYearOut(
        calendar=y.calendar.code, name=y.name, start_date=y.start_date, end_date=y.end_date
    )


def _year_detail(y) -> FiscalYearDetailOut:
    return FiscalYearDetailOut(
        **_year_out(y).model_dump(),
        periods=[
            FiscalPeriodOut(
                number=p.number,
                name=p.name,
                period_type=p.period_type,
                start_date=p.start_date,
                end_date=p.end_date,
            )
            for p in sorted(y.periods, key=lambda p: p.number)
        ],
    )


def _status_out(s) -> PeriodStatusOut:
    p = s.period
    return PeriodStatusOut(
        legal_entity=s.legal_entity.code,
        calendar=p.year.calendar.code,
        year=p.year.name,
        period_number=p.number,
        period_name=p.name,
        period_type=p.period_type,
        start_date=p.start_date,
        end_date=p.end_date,
        status=s.status,
    )


@router.post(
    "/fiscal-calendars",
    response_model=FiscalCalendarOut,
    status_code=201,
    tags=["fiscal-calendars"],
)
def create_fiscal_calendar(body: FiscalCalendarCreate, session: Session = Depends(get_session)):
    return services.create_fiscal_calendar(session, body.code, body.name)


@router.get(
    "/fiscal-calendars", response_model=list[FiscalCalendarOut], tags=["fiscal-calendars"]
)
def list_fiscal_calendars(session: Session = Depends(get_session)):
    return services.list_fiscal_calendars(session)


@router.get(
    "/fiscal-calendars/{code}", response_model=FiscalCalendarOut, tags=["fiscal-calendars"]
)
def read_fiscal_calendar(code: str, session: Session = Depends(get_session)):
    return services.read_fiscal_calendar(session, code)


@router.post(
    "/fiscal-calendars/{code}/years",
    response_model=FiscalYearDetailOut,
    status_code=201,
    tags=["fiscal-calendars"],
)
def create_fiscal_year(
    code: str, body: FiscalYearCreate, session: Session = Depends(get_session)
):
    return _year_detail(
        services.create_fiscal_year(
            session, code, body.start_date, body.name, body.initial_status
        )
    )


@router.get(
    "/fiscal-calendars/{code}/years",
    response_model=list[FiscalYearOut],
    tags=["fiscal-calendars"],
)
def list_fiscal_years(code: str, session: Session = Depends(get_session)):
    return [_year_out(y) for y in services.list_fiscal_years(session, code)]


@router.get(
    "/fiscal-calendars/{code}/years/{name}",
    response_model=FiscalYearDetailOut,
    tags=["fiscal-calendars"],
)
def read_fiscal_year(code: str, name: str, session: Session = Depends(get_session)):
    return _year_detail(services.read_fiscal_year(session, code, name))


@router.get(
    "/legal-entities/{code}/period-statuses",
    response_model=list[PeriodStatusOut],
    tags=["fiscal-calendars"],
)
def list_period_statuses(
    code: str,
    calendar: str | None = None,
    year: str | None = None,
    session: Session = Depends(get_session),
):
    return [_status_out(s) for s in services.list_period_statuses(session, code, calendar, year)]


@router.patch(
    "/legal-entities/{code}/period-statuses/{calendar}/{year}/{number}",
    response_model=PeriodStatusOut,
    tags=["fiscal-calendars"],
)
def patch_period_status(
    code: str,
    calendar: str,
    year: str,
    number: int,
    body: PeriodStatusPatch,
    session: Session = Depends(get_session),
):
    return _status_out(
        services.set_period_status(session, code, calendar, year, number, body.status)
    )


@router.get(
    "/legal-entities/{code}/posting-check",
    response_model=PostingCheckOut,
    tags=["fiscal-calendars"],
)
def posting_check(code: str, on_date: date, session: Session = Depends(get_session)):
    entity = services.read_legal_entity(session, code)
    period = services.get_open_period(session, entity.code, on_date)
    return PostingCheckOut(
        legal_entity=entity.code,
        on_date=on_date,
        calendar=period.year.calendar.code,
        year=period.year.name,
        period_number=period.number,
        period_name=period.name,
        status="OPEN",
    )
