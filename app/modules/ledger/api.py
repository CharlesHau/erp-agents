from datetime import date

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from app.core.db import get_session
from app.core.errors import BusinessRuleViolation
from app.modules.ledger import dimensions as combos
from app.modules.ledger import journals
from app.modules.ledger import posting
from app.modules.ledger import reversals
from app.modules.ledger import services
from app.modules.ledger.schemas import (
    CombinationValueOut,
    DimensionCombinationIn,
    DimensionCombinationOut,
    ChartOfAccountsCreate,
    ChartOfAccountsOut,
    DimensionRuleOut,
    DimensionRulePatch,
    DimensionValueCreate,
    DimensionValueOut,
    DimensionValuePatch,
    FinancialDimensionOut,
    LegalEntitiesPut,
    JournalCreate,
    JournalDetailOut,
    JournalLineIn,
    JournalLineOut,
    JournalLinePatch,
    JournalNameCreate,
    JournalOut,
    JournalNameOut,
    JournalNamePatch,
    LedgerOut,
    LedgerPatch,
    LedgerPut,
    NumberSequenceCreate,
    PeriodOut,
    PostedLineOut,
    PostingOut,
    ReversalRefusalOut,
    ReverseIn,
    ScheduledReversalOut,
    ScheduledRunIn,
    ScheduledRunOut,
    ViolationOut,
    VoucherOut,
    NumberSequenceOut,
    NumberSequencePatch,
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
        journal_sequence=(
            ledger.journal_sequence.code if ledger.journal_sequence is not None else None
        ),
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


# --- Dimensions financières (T-006) ---------------------------------------

def _value_out(session: Session, v) -> DimensionValueOut:
    return DimensionValueOut(
        dimension=v.dimension.code,
        value=v.value,
        name=v.name,
        is_active=v.is_active,
        is_header=v.is_header,
        is_default=v.is_default,
        derived_value=v.derived_value.value if v.derived_value else None,
        attributes=v.attributes or {},
        legal_entities=services._legal_entity_codes(session, v),
    )


def _rule_out(r) -> DimensionRuleOut:
    return DimensionRuleOut(
        chart_of_accounts=r.main_account.chart_of_accounts.code,
        account_number=r.main_account.account_number,
        dimension=r.dimension.code,
        rule=r.rule,
        value=r.value.value if r.value else None,
        default_value=r.default_value.value if r.default_value else None,
        is_editable=r.is_editable,
    )


@router.get(
    "/financial-dimensions",
    response_model=list[FinancialDimensionOut],
    tags=["financial-dimensions"],
)
def list_dimensions(session: Session = Depends(get_session)):
    return [
        FinancialDimensionOut(
            code=d.code, name=d.name, display_order=d.display_order, value_count=n
        )
        for d, n in services.list_dimensions(session)
    ]


@router.get(
    "/financial-dimensions/{code}/values",
    response_model=list[DimensionValueOut],
    tags=["financial-dimensions"],
)
def list_values(
    code: str,
    is_active: bool | None = None,
    legal_entity: str | None = None,
    session: Session = Depends(get_session),
):
    return [
        _value_out(session, v)
        for v in services.list_dimension_values(session, code, is_active, legal_entity)
    ]


@router.get(
    "/financial-dimensions/{code}/values/{value}",
    response_model=DimensionValueOut,
    tags=["financial-dimensions"],
)
def read_value(code: str, value: str, session: Session = Depends(get_session)):
    return _value_out(session, services.read_dimension_value(session, code, value))


@router.post(
    "/financial-dimensions/{code}/values",
    response_model=DimensionValueOut,
    status_code=201,
    tags=["financial-dimensions"],
)
def create_value(code: str, body: DimensionValueCreate, session: Session = Depends(get_session)):
    return _value_out(
        session,
        services.create_dimension_value(
            session, code, body.value, body.name, body.attributes, body.derived_value,
            body.legal_entities,
        ),
    )


@router.patch(
    "/financial-dimensions/{code}/values/{value}",
    response_model=DimensionValueOut,
    tags=["financial-dimensions"],
)
def patch_value(
    code: str, value: str, body: DimensionValuePatch, session: Session = Depends(get_session)
):
    return _value_out(
        session,
        services.update_dimension_value(
            session, code, value, body.name, body.is_active, body.attributes,
            other_fields=(body.model_extra or {}).keys(),
        ),
    )


@router.put(
    "/financial-dimensions/{code}/values/{value}/legal-entities",
    response_model=DimensionValueOut,
    tags=["financial-dimensions"],
)
def put_value_entities(
    code: str,
    value: str,
    body: LegalEntitiesPut | list[str],
    session: Session = Depends(get_session),
):
    codes = body if isinstance(body, list) else body.legal_entities
    return _value_out(session, services.set_value_legal_entities(session, code, value, codes))


@router.get(
    "/charts-of-accounts/{code}/main-accounts/{number}/dimension-rules",
    response_model=list[DimensionRuleOut],
    tags=["financial-dimensions"],
)
def account_rules(code: str, number: str, session: Session = Depends(get_session)):
    account = services.read_main_account(session, code, number)
    rules = services.get_account_rules(session, account.chart_of_accounts.code, number)
    return [_rule_out(r) for r in rules.values()]


@router.get(
    "/charts-of-accounts/{code}/main-accounts/{number}/dimension-rules/{dimension}",
    response_model=DimensionRuleOut,
    tags=["financial-dimensions"],
)
def account_rule(code: str, number: str, dimension: str, session: Session = Depends(get_session)):
    rules = services.get_account_rules(session, code, number, in_url=True)
    dim = services._unknown_dimension(session, dimension, in_url=True)
    rule = rules.get(dim.code)
    if rule is None:
        raise services._not_found(
            f"Aucune règle pour le compte {number} / {dim.code}.", "dimension")
    return _rule_out(rule)


@router.patch(
    "/charts-of-accounts/{code}/main-accounts/{number}/dimension-rules/{dimension}",
    response_model=DimensionRuleOut,
    tags=["financial-dimensions"],
)
def patch_account_rule(
    code: str,
    number: str,
    dimension: str,
    body: DimensionRulePatch,
    session: Session = Depends(get_session),
):
    return _rule_out(
        services.update_dimension_rule(
            session, code, number, dimension,
            body.default_value if "default_value" in body.model_fields_set
            else services._UNSET,
            body.is_editable,
            other_fields=(body.model_extra or {}).keys(),
            in_url=True,
        )
    )


@router.get(
    "/charts-of-accounts/{code}/dimension-rules",
    response_model=list[DimensionRuleOut],
    tags=["financial-dimensions"],
)
def chart_rules(
    code: str,
    dimension: str | None = None,
    rule: str | None = None,
    session: Session = Depends(get_session),
):
    return [_rule_out(r) for r in services.list_chart_rules(session, code, dimension, rule)]


def _combination_out(r: combos.ResolvedCombination) -> DimensionCombinationOut:
    return DimensionCombinationOut(
        display_value=r.display_value,
        account=r.account_number,
        dimensions=[CombinationValueOut(dimension=d, value=v, source=src) for d, v, src in r.values],
    )


@router.post(
    "/legal-entities/{code}/dimension-combinations",
    response_model=DimensionCombinationOut,
    status_code=201,
    tags=["dimension-combinations"],
)
def resolve_combination(
    code: str,
    body: DimensionCombinationIn,
    response: Response,
    dry_run: bool = False,
    session: Session = Depends(get_session),
):
    from app.modules.foundation import services as foundation

    foundation.read_legal_entity(session, code)  # 404 si l'entité de l'URL est inconnue
    result = combos.resolve_combination(
        session, code, body.account, body.dimensions, persist=not dry_run
    )
    if not result.created:
        response.status_code = 200
    return _combination_out(result)


@router.get(
    "/charts-of-accounts/{code}/dimension-combinations/{display_value}",
    response_model=DimensionCombinationOut,
    tags=["dimension-combinations"],
)
def get_combination(code: str, display_value: str, session: Session = Depends(get_session)):
    services.read_chart_of_accounts(session, code)  # 404 si le plan est inconnu
    return _combination_out(combos.read_combination(session, code, display_value))


@router.patch("/legal-entities/{code}/ledger", response_model=LedgerOut, tags=["ledger"])
def patch_ledger(code: str, body: LedgerPatch, session: Session = Depends(get_session)):
    return _ledger_out(
        services.set_ledger_journal_sequence(
            session, code, body.journal_sequence, other_fields=(body.model_extra or {}).keys()
        )
    )


# --- Séquences de numérotation et noms de journaux (T-008) ----------------

def _preview(session: Session, seq) -> str | None:
    try:
        return services.preview_next_number(session, seq.id)
    except BusinessRuleViolation:
        return None  # séquence épuisée


def _sequence_out(session: Session, s) -> NumberSequenceOut:
    return NumberSequenceOut(
        code=s.code, name=s.name, prefix=s.prefix, padding=s.padding,
        next_number=s.next_number, last_allocated=s.last_allocated, is_active=s.is_active,
        is_continuous=s.is_continuous, preview=_preview(session, s),
    )


def _journal_out(j) -> JournalNameOut:
    return JournalNameOut(
        code=j.code, description=j.description, journal_type=j.journal_type,
        voucher_sequence=j.voucher_sequence.code, is_active=j.is_active,
    )


@router.post(
    "/legal-entities/{code}/number-sequences",
    response_model=NumberSequenceOut,
    status_code=201,
    tags=["number-sequences"],
)
def create_sequence(
    code: str, body: NumberSequenceCreate, session: Session = Depends(get_session)
):
    return _sequence_out(
        session, services.create_number_sequence(session, code, **body.model_dump())
    )


@router.get(
    "/legal-entities/{code}/number-sequences",
    response_model=list[NumberSequenceOut],
    tags=["number-sequences"],
)
def list_sequences(code: str, session: Session = Depends(get_session)):
    return [_sequence_out(session, s) for s in services.list_number_sequences(session, code)]


@router.get(
    "/legal-entities/{code}/number-sequences/{seq}",
    response_model=NumberSequenceOut,
    tags=["number-sequences"],
)
def read_sequence(code: str, seq: str, session: Session = Depends(get_session)):
    return _sequence_out(session, services.read_number_sequence(session, code, seq))


@router.patch(
    "/legal-entities/{code}/number-sequences/{seq}",
    response_model=NumberSequenceOut,
    tags=["number-sequences"],
)
def patch_sequence(
    code: str, seq: str, body: NumberSequencePatch, session: Session = Depends(get_session)
):
    return _sequence_out(
        session,
        services.update_number_sequence(
            session, code, seq,
            name=body.name, is_active=body.is_active, next_number=body.next_number,
            prefix=body.prefix, padding=body.padding, is_continuous=body.is_continuous,
            other_fields=(body.model_extra or {}).keys(),
        ),
    )


@router.post(
    "/legal-entities/{code}/journal-names",
    response_model=JournalNameOut,
    status_code=201,
    tags=["journal-names"],
)
def create_journal(code: str, body: JournalNameCreate, session: Session = Depends(get_session)):
    return _journal_out(services.create_journal_name(session, code, **body.model_dump()))


@router.get(
    "/legal-entities/{code}/journal-names",
    response_model=list[JournalNameOut],
    tags=["journal-names"],
)
def list_journals(
    code: str, is_active: bool | None = None, session: Session = Depends(get_session)
):
    return [_journal_out(j) for j in services.list_journal_names(session, code, is_active)]


@router.get(
    "/legal-entities/{code}/journal-names/{journal}",
    response_model=JournalNameOut,
    tags=["journal-names"],
)
def read_journal(code: str, journal: str, session: Session = Depends(get_session)):
    return _journal_out(services.read_journal_name(session, code, journal))


@router.patch(
    "/legal-entities/{code}/journal-names/{journal}",
    response_model=JournalNameOut,
    tags=["journal-names"],
)
def patch_journal(
    code: str, journal: str, body: JournalNamePatch, session: Session = Depends(get_session)
):
    return _journal_out(
        services.update_journal_name(
            session, code, journal,
            description=body.description, is_active=body.is_active,
            voucher_sequence=body.voucher_sequence,
            other_fields=(body.model_extra or {}).keys(),
        )
    )


# --- Saisie du journal général (T-009) --------------------------------------

def _entry_out(session: Session, h) -> JournalOut:
    return JournalOut(
        journal_number=h.journal_number, journal_name=h.journal_name.code,
        description=h.description, status=h.status, posted_at=h.posted_at,
        line_count=journals.count_lines(session, h))


def _line_out(ln, dims) -> JournalLineOut:
    d = ln.transaction_currency.decimals
    return JournalLineOut(
        line_number=ln.line_number, accounting_date=ln.accounting_date,
        voucher_group=ln.voucher_group, account=ln.main_account.account_number,
        account_name=ln.main_account.name, display_value=ln.combination.display_value,
        dimensions=[CombinationValueOut(dimension=c, value=v, source=src) for c, v, src in dims],
        description=ln.description, currency=ln.transaction_currency.code,
        debit=journals.fmt(ln.debit, d), credit=journals.fmt(ln.credit, d),
        reversal_date=ln.reversal_date, proj_id=ln.proj_id, worker=ln.worker,
        quantity=None if ln.quantity is None else str(ln.quantity.normalize()),
    )


@router.post(
    "/legal-entities/{code}/journals", response_model=JournalOut, status_code=201,
    tags=["journals"],
)
def create_draft_journal(code: str, body: JournalCreate, session: Session = Depends(get_session)):
    return _entry_out(
        session, journals.create_journal(session, code, body.journal_name, body.description))


@router.get("/legal-entities/{code}/journals", response_model=list[JournalOut], tags=["journals"])
def list_draft_journals(
    code: str, status: str | None = None, journal_name: str | None = None,
    session: Session = Depends(get_session),
):
    return [_entry_out(session, h)
            for h in journals.list_journals(session, code, status, journal_name)]


@router.get(
    "/legal-entities/{code}/journals/{number}", response_model=JournalDetailOut,
    tags=["journals"],
)
def read_draft_journal(code: str, number: str, session: Session = Depends(get_session)):
    h = journals.read_journal(session, code, number)
    lines = list(h.lines)
    dims = journals.read_dimensions_by_combination(
        session, {ln.dimension_combination_id for ln in lines})
    base = _entry_out(session, h)
    return JournalDetailOut(
        **base.model_dump(),
        lines=[_line_out(ln, dims[ln.dimension_combination_id]) for ln in lines],
        summary=journals.summarize(lines))


@router.delete("/legal-entities/{code}/journals/{number}", status_code=204, tags=["journals"])
def delete_draft_journal(code: str, number: str, session: Session = Depends(get_session)):
    journals.delete_journal(session, code, number)
    return Response(status_code=204)


def _single_line_out(session: Session, ln) -> JournalLineOut:
    dims = journals.read_dimensions_by_combination(session, {ln.dimension_combination_id})
    return _line_out(ln, dims[ln.dimension_combination_id])


@router.post(
    "/legal-entities/{code}/journals/{number}/lines", response_model=JournalLineOut,
    status_code=201, tags=["journals"],
)
def add_journal_line(
    code: str, number: str, body: JournalLineIn, session: Session = Depends(get_session)
):
    return _single_line_out(session, journals.add_line(session, code, number, **body.model_dump()))


@router.patch(
    "/legal-entities/{code}/journals/{number}/lines/{line}", response_model=JournalLineOut,
    tags=["journals"],
)
def patch_journal_line(
    code: str, number: str, line: int, body: JournalLinePatch,
    session: Session = Depends(get_session),
):
    changes = {k: getattr(body, k) for k in body.model_fields_set}
    return _single_line_out(session, journals.update_line(session, code, number, line, changes))


@router.delete(
    "/legal-entities/{code}/journals/{number}/lines/{line}", status_code=204, tags=["journals"]
)
def delete_journal_line(
    code: str, number: str, line: int, session: Session = Depends(get_session)
):
    journals.delete_line(session, code, number, line)
    return Response(status_code=204)


# --- Validation des journaux (T-010) ----------------------------------------

def _voucher_out(e) -> VoucherOut:
    return VoucherOut(
        voucher=e.voucher, provisional=e.provisional, accounting_date=e.accounting_date,
        period=PeriodOut(fiscal_year=e.fiscal_year, number=e.period_number),
        journal_name=e.journal_name, journal_number=e.journal_number,
        transaction_type=e.transaction_type, posted_at=e.posted_at,
        reversed_by=e.reversed_by, reverses=e.reverses, reversal_date=e.reversal_date,
        lines=[
            PostedLineOut(
                line_number=ln.line_number, account=ln.account, display_value=ln.display_value,
                currency=ln.currency, transaction_amount=str(ln.transaction_amount),
                exchange_rate=format(ln.exchange_rate.normalize(), "f"), accounting_amount=str(ln.accounting_amount),
                text=ln.text, reversal_date=ln.reversal_date)
            for ln in e.lines])


@router.post(
    "/legal-entities/{code}/journals/{number}/post", response_model=PostingOut,
    tags=["journals"],
)
def post_journal(
    code: str, number: str, dry_run: bool = False, session: Session = Depends(get_session)
):
    result = posting.post_journal(session, code, number, dry_run=dry_run)
    return PostingOut(
        journal_number=result.journal_number, status=result.status, dry_run=result.dry_run,
        vouchers=[_voucher_out(e) for e in result.entries])


@router.get(
    "/legal-entities/{code}/vouchers/{voucher}", response_model=VoucherOut,
    tags=["vouchers"],
)
def read_voucher(code: str, voucher: str, session: Session = Depends(get_session)):
    return _voucher_out(posting.read_voucher(session, code, voucher))


@router.get(
    "/legal-entities/{code}/general-journal-entries", response_model=list[VoucherOut],
    tags=["vouchers"],
)
def list_general_journal_entries(
    code: str, from_date: date | None = None, to_date: date | None = None,
    journal_name: str | None = None, transaction_type: str | None = None,
    account: str | None = None, session: Session = Depends(get_session),
):
    return [_voucher_out(e) for e in posting.list_entries(
        session, code, from_date, to_date, journal_name, transaction_type, account)]


# --- Contre-passation et extourne à date (T-011) -----------------------------

@router.post(
    "/legal-entities/{code}/vouchers/{voucher}/reverse", response_model=VoucherOut,
    tags=["vouchers"],
)
def reverse_voucher(
    code: str, voucher: str, body: ReverseIn | None = None, dry_run: bool = False,
    session: Session = Depends(get_session),
):
    body = body or ReverseIn()
    return _voucher_out(reversals.reverse_entry(
        session, code, voucher, accounting_date=body.accounting_date,
        journal_name=body.journal_name, text=body.text, dry_run=dry_run))


def _scheduled_out(s) -> ScheduledReversalOut:
    return ScheduledReversalOut(
        voucher=s.voucher, accounting_date=s.accounting_date, reversal_date=s.reversal_date,
        journal_name=s.journal_name)


@router.get(
    "/legal-entities/{code}/scheduled-reversals", response_model=list[ScheduledReversalOut],
    tags=["vouchers"],
)
def list_scheduled_reversals(code: str, up_to: date, session: Session = Depends(get_session)):
    return [_scheduled_out(s) for s in reversals.list_scheduled_reversals(session, code, up_to)]


@router.post(
    "/legal-entities/{code}/scheduled-reversals/run", response_model=ScheduledRunOut,
    tags=["vouchers"],
)
def run_scheduled_reversals(
    code: str, body: ScheduledRunIn, dry_run: bool = False,
    session: Session = Depends(get_session),
):
    r = reversals.run_scheduled_reversals(session, code, body.up_to, dry_run=dry_run)
    return ScheduledRunOut(
        up_to=r.up_to, dry_run=r.dry_run, created=[_voucher_out(e) for e in r.created],
        pending=[_scheduled_out(s) for s in r.pending],
        refused=[ReversalRefusalOut(
            voucher=x.voucher, reversal_date=x.reversal_date,
            violations=[ViolationOut(code=v.code, message=v.message, field=v.field,
                         line_number=v.line_number, voucher_group=v.voucher_group)
                        for v in x.violations]) for x in r.refused])
