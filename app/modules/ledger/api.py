from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from app.core.db import get_session
from app.modules.ledger import services
from app.modules.ledger.schemas import (
    ChartOfAccountsCreate,
    ChartOfAccountsOut,
    LedgerOut,
    LedgerPut,
    MainAccountCreate,
    MainAccountOut,
    MainAccountPatch,
    ReportingNatureDetailOut,
    ReportingNatureOut,
    ReportingNatureTreeOut,
)

router = APIRouter()


def _chart_out(session: Session, c) -> ChartOfAccountsOut:
    return ChartOfAccountsOut(
        code=c.code, name=c.name, account_count=services.count_accounts(session, c)
    )


def _account_out(a) -> MainAccountOut:
    return MainAccountOut(
        chart_of_accounts=a.chart_of_accounts.code,
        account_number=a.account_number,
        account_class=a.account_class,
        name=a.name,
        account_type=a.account_type,
        origin=a.origin,
        reporting_nature=a.reporting_nature.code if a.reporting_nature else None,
        allow_manual_entry=a.allow_manual_entry,
        is_control_account=a.is_control_account,
        party_group_code=a.party_group_code,
        is_bank=a.is_bank,
        is_fixed_asset=a.is_fixed_asset,
        requires_reversal_date=a.requires_reversal_date,
        must_be_zero_at_closing=a.must_be_zero_at_closing,
        is_statistical=a.is_statistical,
        posting_event=a.posting_event,
        is_active=a.is_active,
    )


def _nature_fields(n) -> dict:
    return dict(
        code=n.code,
        name=n.name,
        is_header=n.is_header,
        parent=n.parent.code if n.parent else None,
        excluded_from_financial_statements=n.excluded_from_financial_statements,
    )


def _ledger_out(ledger) -> LedgerOut:
    return LedgerOut(
        legal_entity=ledger.legal_entity.code,
        chart_of_accounts=ledger.chart_of_accounts.code,
        fiscal_calendar=ledger.fiscal_calendar.code,
    )


# --- Charts of accounts ---------------------------------------------------

@router.post(
    "/charts-of-accounts",
    response_model=ChartOfAccountsOut,
    status_code=201,
    tags=["charts-of-accounts"],
)
def create_chart(body: ChartOfAccountsCreate, session: Session = Depends(get_session)):
    return _chart_out(session, services.create_chart_of_accounts(session, body.code, body.name))


@router.get(
    "/charts-of-accounts", response_model=list[ChartOfAccountsOut], tags=["charts-of-accounts"]
)
def list_charts(session: Session = Depends(get_session)):
    return [_chart_out(session, c) for c in services.list_charts_of_accounts(session)]


@router.get(
    "/charts-of-accounts/{code}", response_model=ChartOfAccountsOut, tags=["charts-of-accounts"]
)
def read_chart(code: str, session: Session = Depends(get_session)):
    return _chart_out(session, services.read_chart_of_accounts(session, code))


@router.get(
    "/charts-of-accounts/{code}/main-accounts",
    response_model=list[MainAccountOut],
    tags=["charts-of-accounts"],
)
def list_accounts(
    code: str,
    account_class: str | None = None,
    account_type: str | None = None,
    reporting_nature: str | None = None,
    is_active: bool | None = None,
    session: Session = Depends(get_session),
):
    return [
        _account_out(a)
        for a in services.list_main_accounts(
            session, code, account_class, account_type, reporting_nature, is_active
        )
    ]


@router.get(
    "/charts-of-accounts/{code}/main-accounts/{number}",
    response_model=MainAccountOut,
    tags=["charts-of-accounts"],
)
def read_account(code: str, number: str, session: Session = Depends(get_session)):
    return _account_out(services.read_main_account(session, code, number))


@router.post(
    "/charts-of-accounts/{code}/main-accounts",
    response_model=MainAccountOut,
    status_code=201,
    tags=["charts-of-accounts"],
)
def create_account(code: str, body: MainAccountCreate, session: Session = Depends(get_session)):
    return _account_out(services.create_main_account(session, code, **body.model_dump()))


@router.patch(
    "/charts-of-accounts/{code}/main-accounts/{number}",
    response_model=MainAccountOut,
    tags=["charts-of-accounts"],
)
def patch_account(
    code: str, number: str, body: MainAccountPatch, session: Session = Depends(get_session)
):
    return _account_out(
        services.update_main_account(
            session,
            code,
            number,
            body.name,
            body.is_active,
            body.allow_manual_entry,
            other_fields=(body.model_extra or {}).keys(),
        )
    )


# --- Reporting natures ----------------------------------------------------

@router.get(
    "/reporting-natures", response_model=list[ReportingNatureTreeOut], tags=["reporting-natures"]
)
def list_natures(session: Session = Depends(get_session)):
    return [
        ReportingNatureTreeOut(
            **_nature_fields(n),
            children=[ReportingNatureOut(**_nature_fields(c)) for c in n.children],
        )
        for n in services.list_reporting_natures(session)
    ]


@router.get(
    "/reporting-natures/{code}",
    response_model=ReportingNatureDetailOut,
    tags=["reporting-natures"],
)
def read_nature(code: str, chart: str | None = None, session: Session = Depends(get_session)):
    nature = services.read_reporting_nature(session, code)
    accounts = services.list_nature_accounts(session, nature, chart) if chart else []
    return ReportingNatureDetailOut(
        **_nature_fields(nature),
        chart_of_accounts=chart.strip().upper() if chart else None,
        main_accounts=[_account_out(a) for a in accounts],
    )


# --- Ledger (ADR-003) -----------------------------------------------------

@router.put(
    "/legal-entities/{code}/ledger",
    response_model=LedgerOut,
    status_code=201,
    tags=["ledger"],
)
def put_ledger(
    code: str, body: LedgerPut, response: Response, session: Session = Depends(get_session)
):
    ledger, created = services.create_ledger(
        session, code, body.chart_of_accounts, body.fiscal_calendar
    )
    response.status_code = 201 if created else 200
    return _ledger_out(ledger)


@router.get("/legal-entities/{code}/ledger", response_model=LedgerOut, tags=["ledger"])
def read_ledger(code: str, session: Session = Depends(get_session)):
    return _ledger_out(services.read_ledger(session, code))
