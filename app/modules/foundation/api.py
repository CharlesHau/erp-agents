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
    LegalEntityCreate,
    LegalEntityOut,
    LegalEntityPatch,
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
    from_currency: str,
    to_currency: str,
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
