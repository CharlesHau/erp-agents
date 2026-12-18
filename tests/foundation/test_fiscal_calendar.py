from datetime import date, timedelta
import pytest

from sqlalchemy import func, select

from app.modules.foundation.models import FiscalPeriod, FiscalYear, LedgerPeriodStatus
from tests.foundation.conftest import assert_error


def _d(s):
    return date.fromisoformat(s)


def _operating(year_json):
    return [p for p in year_json["periods"] if p["period_type"] == "OPERATING"]


def _assert_exact_cover(year_json):
    ops = _operating(year_json)
    assert [p["number"] for p in ops] == list(range(1, 13))
    assert _d(ops[0]["start_date"]) == _d(year_json["start_date"])
    assert _d(ops[-1]["end_date"]) == _d(year_json["end_date"])
    for a, b in zip(ops, ops[1:]):
        assert _d(b["start_date"]) == _d(a["end_date"]) + timedelta(days=1)
    for p in ops:
        assert _d(p["start_date"]) <= _d(p["end_date"])


# --- Calendars ---------------------------------------------------------------

def test_calendar_create_list_read(make_calendar, client):
    r = make_calendar("JUL-JUN", "Juillet-Juin")
    assert r.status_code == 201
    assert r.json() == {"code": "JUL-JUN", "name": "Juillet-Juin"}
    make_calendar("CIVIL", "Civil")
    assert [c["code"] for c in client.get("/fiscal-calendars").json()] == ["CIVIL", "JUL-JUN"]
    assert client.get("/fiscal-calendars/JUL-JUN").json()["name"] == "Juillet-Juin"


def test_calendar_duplicate_409(make_calendar):
    make_calendar()
    assert_error(make_calendar(), 409, "REF-DUPLICATE")


def test_calendar_code_invalid(make_calendar):
    assert_error(make_calendar("", "x"), 422, "REF-INVALID")
    assert_error(make_calendar("X" * 21, "x"), 422, "REF-INVALID")
    assert make_calendar("X" * 20, "x").status_code == 201


def test_calendar_unknown_404(client, make_fiscal_year):
    assert_error(client.get("/fiscal-calendars/NOPE"), 404, "REF-NOT-FOUND")
    assert_error(client.get("/fiscal-calendars/NOPE/years"), 404, "REF-NOT-FOUND")
    assert_error(make_fiscal_year(calendar="NOPE"), 404, "REF-NOT-FOUND")


def test_year_unknown_404(client, make_calendar):
    make_calendar()
    assert_error(client.get("/fiscal-calendars/JUL-JUN/years/2099-2100"), 404, "REF-NOT-FOUND")


# --- Critère 1 ---------------------------------------------------------------

def test_c01_year_creation_generates_14_periods(make_calendar, make_fiscal_year, client):
    make_calendar()
    r = make_fiscal_year(start_date="2026-07-01")
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["name"] == "2026-2027"
    assert body["start_date"] == "2026-07-01"
    assert body["end_date"] == "2027-06-30"
    periods = {p["number"]: p for p in body["periods"]}
    assert sorted(periods) == list(range(14))
    p0, p1, p8, p12, p13 = (periods[n] for n in (0, 1, 8, 12, 13))
    assert (p0["period_type"], p0["start_date"], p0["end_date"]) == (
        "OPENING", "2026-07-01", "2026-07-01")
    assert (p1["period_type"], p1["start_date"], p1["end_date"]) == (
        "OPERATING", "2026-07-01", "2026-07-31")
    assert (p8["start_date"], p8["end_date"]) == ("2027-02-01", "2027-02-28")
    assert (p12["start_date"], p12["end_date"]) == ("2027-06-01", "2027-06-30")
    assert (p13["period_type"], p13["start_date"], p13["end_date"]) == (
        "CLOSING", "2027-06-30", "2027-06-30")
    # read back
    got = client.get("/fiscal-calendars/JUL-JUN/years/2026-2027").json()
    assert got == body


def test_c01_leap_february(make_calendar, make_fiscal_year):
    make_calendar()
    body = make_fiscal_year(start_date="2027-07-01").json()
    p8 = [p for p in body["periods"] if p["number"] == 8][0]
    assert p8["end_date"] == "2028-02-29"


def test_year_custom_name(make_calendar, make_fiscal_year):
    make_calendar()
    r = make_fiscal_year(name="FY26")
    assert r.status_code == 201 and r.json()["name"] == "FY26"


# --- Critère 2 ---------------------------------------------------------------

def test_c02_operating_periods_cover_year_from_july(make_calendar, make_fiscal_year):
    make_calendar()
    _assert_exact_cover(make_fiscal_year(start_date="2026-07-01").json())


def test_c02_operating_periods_cover_year_from_january(make_calendar, make_fiscal_year):
    make_calendar()
    body = make_fiscal_year(start_date="2027-01-01").json()
    assert body["name"] == "2027"  # exercice sur une année civile
    assert body["end_date"] == "2027-12-31"
    _assert_exact_cover(body)
    ops = _operating(body)
    assert ops[1]["start_date"] == "2027-02-01" and ops[1]["end_date"] == "2027-02-28"


@pytest.mark.parametrize("start", ["2026-07-15", "2027-01-31", "2028-02-29", "2026-07-02"])
def test_c02_start_date_must_be_first_of_month(make_calendar, make_fiscal_year, start):
    make_calendar()
    assert_error(make_fiscal_year(start_date=start), 422, "REF-INVALID", "start_date")


def test_c02_close_periods_one_day(make_calendar, make_fiscal_year):
    make_calendar()
    body = make_fiscal_year(start_date="2026-07-01").json()
    p = {x["number"]: x for x in body["periods"]}
    assert p[0]["start_date"] == p[0]["end_date"] == "2026-07-01"
    assert p[13]["start_date"] == p[13]["end_date"] == "2027-06-30"


# --- Critère 3 ---------------------------------------------------------------

def test_c03_contiguity(make_calendar, make_fiscal_year, client):
    make_calendar()
    assert make_fiscal_year(start_date="2026-07-01").status_code == 201
    assert make_fiscal_year(start_date="2027-07-01").status_code == 201
    assert make_fiscal_year(start_date="2025-07-01").status_code == 201
    assert_error(make_fiscal_year(start_date="2029-09-01"), 422, "REF-INVALID")
    assert_error(make_fiscal_year(start_date="2027-01-01"), 422, "REF-INVALID")
    # gap before the first year
    assert_error(make_fiscal_year(start_date="2023-07-01"), 422, "REF-INVALID")
    names = [y["name"] for y in client.get("/fiscal-calendars/JUL-JUN/years").json()]
    assert names == ["2025-2026", "2026-2027", "2027-2028"]


def test_c03_gap_after_last(make_calendar, make_fiscal_year):
    make_calendar()
    make_fiscal_year(start_date="2026-07-01")
    assert_error(make_fiscal_year(start_date="2028-09-01"), 422, "REF-INVALID")


def test_c03_same_name_409(make_calendar, make_fiscal_year):
    make_calendar()
    make_fiscal_year(start_date="2026-07-01")
    assert_error(make_fiscal_year(start_date="2026-07-01"), 409, "REF-DUPLICATE")


def test_c03_duplicate_name_checked_before_contiguity(make_calendar, make_fiscal_year):
    make_calendar()
    make_fiscal_year(start_date="2026-07-01")
    # non-contiguous start but same explicit name -> 409 (ADR/lead note)
    assert_error(
        make_fiscal_year(start_date="2035-07-01", name="2026-2027"), 409, "REF-DUPLICATE"
    )


def test_years_sorted_by_date(make_calendar, make_fiscal_year, client):
    make_calendar()
    make_fiscal_year(start_date="2026-07-01")
    make_fiscal_year(start_date="2025-07-01")
    make_fiscal_year(start_date="2027-07-01")
    years = client.get("/fiscal-calendars/JUL-JUN/years").json()
    assert [y["start_date"] for y in years] == ["2025-07-01", "2026-07-01", "2027-07-01"]


def test_calendars_have_independent_years(make_calendar, make_fiscal_year):
    make_calendar("A", "A")
    make_calendar("B", "B")
    assert make_fiscal_year("A", "2026-07-01").status_code == 201
    assert make_fiscal_year("B", "2030-01-01").status_code == 201


# --- Atomicity -------------------------------------------------------------

def test_year_creation_failure_leaves_nothing(
    fr01_fy2026, make_fiscal_year, db_session
):
    periods_before = db_session.scalar(select(func.count()).select_from(FiscalPeriod))
    status_before = db_session.scalar(select(func.count()).select_from(LedgerPeriodStatus))
    years_before = db_session.scalar(select(func.count()).select_from(FiscalYear))
    assert_error(make_fiscal_year(start_date="2026-07-01"), 409, "REF-DUPLICATE")
    assert_error(make_fiscal_year(start_date="2040-07-01"), 422, "REF-INVALID")
    assert_error(make_fiscal_year(start_date="2027-07-01", initial_status="BAD"), 422, "REF-INVALID")
    assert db_session.scalar(select(func.count()).select_from(FiscalPeriod)) == periods_before
    assert (
        db_session.scalar(select(func.count()).select_from(LedgerPeriodStatus)) == status_before
    )
    assert db_session.scalar(select(func.count()).select_from(FiscalYear)) == years_before


def test_year_too_long_name_invalid(make_calendar, make_fiscal_year):
    make_calendar()
    assert_error(make_fiscal_year(name="N" * 21), 422, "REF-INVALID")
