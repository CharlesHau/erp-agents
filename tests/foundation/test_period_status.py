import pytest
from sqlalchemy import func, select

from app.core.errors import BusinessRuleViolation
from app.modules.foundation import services
from app.modules.foundation.models import LedgerPeriodStatus
from tests.foundation.conftest import assert_error


def _statuses(client, entity, **params):
    r = client.get(f"/legal-entities/{entity}/period-statuses", params=params)
    assert r.status_code == 200, r.text
    return r.json()


# --- Critère 4 ---------------------------------------------------------------

def test_c04_initial_status_closed_two_entities(
    make_currency, make_entity, make_calendar, make_fiscal_year, make_ledger, client, db_session
):
    make_currency("EUR", "Euro", 2)
    make_currency("CHF", "Franc", 2)
    make_entity("FR01", accounting_currency="EUR")
    make_entity("CH01", country_code="CH", accounting_currency="CHF")
    make_calendar()
    make_ledger("FR01")
    make_ledger("CH01")
    assert make_fiscal_year(initial_status="CLOSED").status_code == 201
    total = 0
    for code in ("FR01", "CH01"):
        rows = _statuses(client, code, calendar="JUL-JUN", year="2026-2027")
        assert len(rows) == 14
        assert {r["status"] for r in rows} == {"CLOSED"}
        total += len(rows)
    assert total == 28
    assert db_session.scalar(select(func.count()).select_from(LedgerPeriodStatus)) == 28


def test_c04_default_initial_status_open(fr01_fy2026, client):
    rows = _statuses(client, "FR01")
    assert len(rows) == 14 and {r["status"] for r in rows} == {"OPEN"}


def test_c04_initial_status_lowercase_accepted(
    make_currency, make_entity, make_calendar, make_fiscal_year, make_ledger, client
):
    make_currency("EUR")
    make_entity("FR01")
    make_calendar()
    make_ledger("FR01")
    assert make_fiscal_year(initial_status="on_hold").status_code == 201
    assert {r["status"] for r in _statuses(client, "FR01")} == {"ON_HOLD"}


def test_c04_initial_status_unknown_rejected(make_calendar, make_fiscal_year):
    make_calendar()
    assert_error(make_fiscal_year(initial_status="OUVERT"), 422, "REF-INVALID")


def test_status_list_sorted_and_filtered(fr01_fy2026, make_fiscal_year, client):
    make_fiscal_year(start_date="2025-07-01")
    rows = _statuses(client, "FR01")
    assert len(rows) == 28
    keys = [(r["start_date"], r["period_number"]) for r in rows]
    assert keys == sorted(keys)
    only = _statuses(client, "FR01", calendar="JUL-JUN", year="2025-2026")
    assert len(only) == 14 and {r["year"] for r in only} == {"2025-2026"}
    assert_error(
        client.get("/legal-entities/FR01/period-statuses", params={"calendar": "NOPE"}),
        404, "REF-NOT-FOUND",
    )
    assert_error(client.get("/legal-entities/XX99/period-statuses"), 404, "REF-NOT-FOUND")


# --- Critère 5 ---------------------------------------------------------------

def test_c05_new_ledger_gets_on_hold_rows(
    fr01_fy2026, make_entity, make_currency, make_ledger, client
):
    # ADR-003 : l'entité seule n'a aucune ligne ; c'est la création du ledger qui les crée.
    make_currency("CHF")
    make_entity("BE01", country_code="BE", accounting_currency="EUR")
    assert _statuses(client, "BE01") == []
    make_ledger("BE01")
    rows = _statuses(client, "BE01")
    assert len(rows) == 14 and {r["status"] for r in rows} == {"ON_HOLD"}
    assert {r["status"] for r in _statuses(client, "FR01")} == {"OPEN"}


# --- Critère 6 / RG-03 / RG-12 positive -------------------------------------

def test_c06_posting_check_open(fr01_fy2026, posting_check):
    r = posting_check("FR01", "2026-07-15")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body == {
        "legal_entity": "FR01",
        "on_date": "2026-07-15",
        "calendar": "JUL-JUN",
        "year": "2026-2027",
        "period_number": 1,
        "period_name": body["period_name"],
        "status": "OPEN",
    }
    assert body["period_name"]


def test_posting_check_unknown_entity_404(fr01_fy2026, posting_check):
    assert_error(posting_check("ZZ99", "2026-07-15"), 404, "REF-NOT-FOUND")


def test_posting_check_bad_date_422(fr01_fy2026, posting_check):
    assert posting_check("FR01", "pas-une-date").status_code == 422


# --- Critère 7 / RG-12 -------------------------------------------------------

def test_c07_rg12_on_hold_and_closed_block(
    fr01_fy2026, make_currency, make_entity, make_ledger, set_status, posting_check
):
    make_currency("CHF")
    make_entity("CH01", country_code="CH", accounting_currency="CHF")
    make_ledger("CH01")
    set_status("CH01", 1, "OPEN")
    for st in ("ON_HOLD", "CLOSED"):
        r = set_status("FR01", 1, st)
        assert r.status_code == 200 and r.json()["status"] == st
        resp = posting_check("FR01", "2026-07-15")
        assert_error(resp, 422, "RG-12")
        msg = resp.json()["errors"][0]["message"]
        assert st in msg and "1" in msg
        # independent per entity
        assert posting_check("CH01", "2026-07-15").status_code == 200
    # re-open
    set_status("FR01", 1, "OPEN")
    assert posting_check("FR01", "2026-07-15").status_code == 200


def test_rg12_other_periods_unaffected(fr01_fy2026, set_status, posting_check):
    set_status("FR01", 1, "CLOSED")
    assert posting_check("FR01", "2026-08-01").status_code == 200
    assert_error(posting_check("FR01", "2026-07-31"), 422, "RG-12")


def test_rg12_status_lowercase_accepted(fr01_fy2026, set_status, posting_check):
    r = set_status("FR01", 2, "closed")
    assert r.status_code == 200 and r.json()["status"] == "CLOSED"
    assert_error(posting_check("FR01", "2026-08-10"), 422, "RG-12")


# --- Critère 8 / RG-03 -------------------------------------------------------

def test_c08_rg03_no_year(fr01_fy2026, posting_check):
    assert_error(posting_check("FR01", "2030-07-15"), 422, "RG-03")


def test_rg03_year_boundaries(fr01_fy2026, posting_check):
    assert_error(posting_check("FR01", "2026-06-30"), 422, "RG-03")
    assert posting_check("FR01", "2026-07-01").status_code == 200
    assert posting_check("FR01", "2027-06-30").status_code == 200
    assert_error(posting_check("FR01", "2027-07-01"), 422, "RG-03")


def test_rg03_period_boundaries(fr01_fy2026, posting_check):
    for d, n in [
        ("2026-07-01", 1), ("2026-07-31", 1), ("2026-08-01", 2),
        ("2027-02-28", 8), ("2027-03-01", 9), ("2027-06-01", 12), ("2027-06-30", 12),
    ]:
        r = posting_check("FR01", d)
        assert r.status_code == 200, (d, r.text)
        assert r.json()["period_number"] == n, d


def test_rg03_gap_between_years_not_possible_but_unrelated_date(fr01_fy2026, posting_check):
    assert_error(posting_check("FR01", "1999-12-31"), 422, "RG-03")


def test_rg03_error_precedes_status(
    make_currency, make_entity, make_calendar, make_ledger, posting_check
):
    # entity, calendar and ledger but no year at all
    make_currency("EUR")
    make_entity("FR01")
    make_calendar()
    make_ledger("FR01")
    assert_error(posting_check("FR01", "2026-07-15"), 422, "RG-03")


# --- Critère 9 ---------------------------------------------------------------

def test_c09_opening_closing_do_not_matter(fr01_fy2026, set_status, posting_check):
    assert set_status("FR01", 0, "CLOSED").status_code == 200
    assert set_status("FR01", 13, "CLOSED").status_code == 200
    r1 = posting_check("FR01", "2026-07-01")
    assert r1.status_code == 200 and r1.json()["period_number"] == 1
    r12 = posting_check("FR01", "2027-06-30")
    assert r12.status_code == 200 and r12.json()["period_number"] == 12


def test_c09_closing_period1_blocks_july1_even_if_opening_open(
    fr01_fy2026, set_status, posting_check
):
    set_status("FR01", 1, "CLOSED")
    assert_error(posting_check("FR01", "2026-07-01"), 422, "RG-12")


def test_c09_opening_closing_not_found_by_date_when_only_they_exist(
    fr01_fy2026, set_status, posting_check
):
    # Setting period 12 to ON_HOLD blocks 30/06 although period 13 is OPEN.
    set_status("FR01", 12, "ON_HOLD")
    assert_error(posting_check("FR01", "2027-06-30"), 422, "RG-12")


# --- Critère 10 --------------------------------------------------------------

def test_c10_new_entity_cannot_post_until_opened(
    fr01_fy2026, make_entity, make_ledger, set_status, posting_check
):
    make_entity("BE01", country_code="BE", accounting_currency="EUR")
    make_ledger("BE01")
    resp = posting_check("BE01", "2026-07-15")
    assert_error(resp, 422, "RG-12")
    assert "ON_HOLD" in resp.json()["errors"][0]["message"]
    set_status("BE01", 1, "OPEN")
    assert posting_check("BE01", "2026-07-15").status_code == 200
    assert_error(posting_check("BE01", "2026-08-15"), 422, "RG-12")


# --- Critère 11 --------------------------------------------------------------

def test_c11_unknown_status_invalid(fr01_fy2026, set_status):
    assert_error(set_status("FR01", 1, "OUVERT"), 422, "REF-INVALID")
    assert_error(set_status("FR01", 1, ""), 422, "REF-INVALID")


def test_c11_period_14_not_found(fr01_fy2026, set_status):
    assert_error(set_status("FR01", 14, "OPEN"), 404, "REF-NOT-FOUND")


def test_c11_period_negative_or_missing(fr01_fy2026, set_status, client):
    assert_error(set_status("FR01", -1, "OPEN"), 404, "REF-NOT-FOUND")
    r = client.patch(
        "/legal-entities/FR01/period-statuses/JUL-JUN/2026-2027/",
        json={"status": "OPEN"},
    )
    assert r.status_code == 404


def test_patch_unknown_entity_calendar_year(fr01_fy2026, set_status):
    assert_error(set_status("ZZ99", 1, "OPEN"), 404, "REF-NOT-FOUND")
    assert_error(set_status("FR01", 1, "OPEN", calendar="NOPE"), 404, "REF-NOT-FOUND")
    assert_error(set_status("FR01", 1, "OPEN", year="2099-2100"), 404, "REF-NOT-FOUND")


# --- get_open_period (service) ---------------------------------------------

def test_get_open_period_service(fr01_fy2026, set_status, db_session):
    from datetime import date

    p = services.get_open_period(db_session, "FR01", date(2026, 7, 15))
    assert p.number == 1 and p.period_type == "OPERATING"
    set_status("FR01", 1, "ON_HOLD")
    with pytest.raises(BusinessRuleViolation) as e:
        services.get_open_period(db_session, "FR01", date(2026, 7, 15))
    assert e.value.code == "RG-12"
    with pytest.raises(BusinessRuleViolation) as e:
        services.get_open_period(db_session, "FR01", date(2030, 7, 15))
    assert e.value.code == "RG-03"


def test_get_open_period_unknown_entity(fr01_fy2026, db_session):
    from datetime import date

    with pytest.raises(BusinessRuleViolation) as e:
        services.get_open_period(db_session, "ZZ99", date(2026, 7, 15))
    assert e.value.code == "REF-UNKNOWN"  # service-level reference (T-003 convention)


# --- Critère 12 (partiel : isolation de T-003) ------------------------------

def test_c12_entity_creation_without_calendar_ok(make_currency, make_entity, client):
    make_currency("EUR")
    make_entity("FR01")
    assert _statuses(client, "FR01") == []
