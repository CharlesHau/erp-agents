from sqlalchemy import func, select

from app.modules.foundation.models import LedgerPeriodStatus, LegalEntity
from tests.ledger.conftest import assert_error


def _rows(db_session, entity_code):
    return db_session.scalar(
        select(func.count())
        .select_from(LedgerPeriodStatus)
        .join(LegalEntity, LegalEntity.id == LedgerPeriodStatus.legal_entity_id)
        .where(LegalEntity.code == entity_code)
    )


def _put(client, entity, chart="PCG-CABINET", cal="JUL-JUN"):
    return client.put(f"/legal-entities/{entity}/ledger",
                      json={"chart_of_accounts": chart, "fiscal_calendar": cal})


def _base(make_currency, make_entity, make_calendar, client):
    make_currency("EUR", "Euro", 2)
    make_entity("FR01", "France 01", "FR", "EUR")
    assert make_calendar().status_code == 201
    assert client.post("/charts-of-accounts",
                       json={"code": "PCG-CABINET", "name": "Plan"}).status_code == 201
    # Un ledger exige un plan qui contient au moins un compte (T-012).
    assert client.post("/charts-of-accounts/PCG-CABINET/main-accounts", json={
        "account_number": "530000", "name": "Caisse", "account_type": "ASSET"}).status_code == 201


# --- Critère 6 ------------------------------------------------------------------------

def test_c06_create_ledger_201_then_200_identical(
    client, make_currency, make_entity, make_calendar
):
    _base(make_currency, make_entity, make_calendar, client)
    r = _put(client, "FR01")
    assert r.status_code == 201, r.text
    assert r.json() == {"legal_entity": "FR01", "chart_of_accounts": "PCG-CABINET",
                        "fiscal_calendar": "JUL-JUN", "journal_sequence": None}
    r2 = _put(client, "FR01")
    assert r2.status_code == 200 and r2.json() == r.json()
    assert client.get("/legal-entities/FR01/ledger").json() == r.json()


def test_c06_lowercase_codes_normalized(client, make_currency, make_entity, make_calendar):
    _base(make_currency, make_entity, make_calendar, client)
    r = _put(client, "FR01", "pcg-cabinet", "jul-jun")
    assert r.status_code == 201, r.text


def test_c06_other_calendar_refused_immutable(
    client, db_session, make_currency, make_entity, make_calendar
):
    _base(make_currency, make_entity, make_calendar, client)
    assert make_calendar("CAL-B", "Autre").status_code == 201
    assert _put(client, "FR01").status_code == 201
    assert_error(_put(client, "FR01", cal="CAL-B"), 422, "REF-INVALID")
    assert client.get("/legal-entities/FR01/ledger").json()["fiscal_calendar"] == "JUL-JUN"


def test_c06_other_chart_refused_immutable(client, make_currency, make_entity, make_calendar):
    _base(make_currency, make_entity, make_calendar, client)
    client.post("/charts-of-accounts", json={"code": "AUTRE", "name": "x"})
    client.post("/charts-of-accounts/AUTRE/main-accounts", json={
        "account_number": "530000", "name": "Caisse", "account_type": "ASSET"})
    assert _put(client, "FR01").status_code == 201
    assert_error(_put(client, "FR01", chart="AUTRE"), 422, "REF-INVALID")
    assert client.get("/legal-entities/FR01/ledger").json()["chart_of_accounts"] == "PCG-CABINET"


def test_c06_unknown_calendar(client, make_currency, make_entity, make_calendar):
    _base(make_currency, make_entity, make_calendar, client)
    assert_error(_put(client, "FR01", cal="NOPE"), 422, "REF-UNKNOWN", "fiscal_calendar")
    assert client.get("/legal-entities/FR01/ledger").status_code == 404


def test_c06_unknown_chart(client, make_currency, make_entity, make_calendar):
    _base(make_currency, make_entity, make_calendar, client)
    assert_error(_put(client, "FR01", chart="NOPE"), 422, "REF-UNKNOWN", "chart_of_accounts")


def test_c06_both_unknown_reported_together(client, make_currency, make_entity, make_calendar):
    _base(make_currency, make_entity, make_calendar, client)
    r = _put(client, "FR01", chart="NOPE", cal="NOPE")
    assert r.status_code == 422
    assert {e["field"] for e in r.json()["errors"]} == {"chart_of_accounts", "fiscal_calendar"}


def test_c06_unknown_entity_put_and_get_404(client, make_calendar):
    make_calendar()
    client.post("/charts-of-accounts", json={"code": "PCG-CABINET", "name": "Plan"})
    assert_error(_put(client, "ZZ99"), 404, "REF-NOT-FOUND")
    assert_error(client.get("/legal-entities/ZZ99/ledger"), 404, "REF-NOT-FOUND")


def test_c06_get_entity_without_ledger_404(client, make_currency, make_entity):
    make_currency("EUR", "Euro", 2)
    make_entity("FR01", "France 01", "FR", "EUR")
    assert_error(client.get("/legal-entities/FR01/ledger"), 404, "REF-NOT-FOUND")


def test_c06_missing_body_field_422(client, make_currency, make_entity, make_calendar):
    _base(make_currency, make_entity, make_calendar, client)
    r = client.put("/legal-entities/FR01/ledger", json={"chart_of_accounts": "PCG-CABINET"})
    assert r.status_code == 422


# --- Critère 7 : ADR-003 --------------------------------------------------------------

def test_c07_entity_without_ledger_has_no_status_rows(
    db_session, client, make_currency, make_entity, make_calendar, make_fiscal_year
):
    make_currency("EUR", "Euro", 2)
    make_calendar()
    assert make_fiscal_year().status_code == 201
    make_entity("FR01", "France 01", "FR", "EUR")
    assert _rows(db_session, "FR01") == 0
    assert client.get("/legal-entities/FR01/period-statuses").json() == []


def test_c07_ledger_creates_14_on_hold_rows_per_year(
    db_session, client, make_currency, make_entity, make_calendar, make_fiscal_year, make_ledger
):
    make_currency("EUR", "Euro", 2)
    make_entity("FR01", "France 01", "FR", "EUR")
    make_calendar()
    assert make_fiscal_year(start_date="2025-07-01").status_code == 201
    assert make_fiscal_year(start_date="2026-07-01").status_code == 201
    assert _rows(db_session, "FR01") == 0
    make_ledger("FR01")
    assert _rows(db_session, "FR01") == 28
    sts = client.get("/legal-entities/FR01/period-statuses").json()
    assert len(sts) == 28 and {s["status"] for s in sts} == {"ON_HOLD"}


def test_c07_second_put_does_not_duplicate_rows(
    db_session, client, make_currency, make_entity, make_calendar, make_fiscal_year, make_ledger
):
    make_currency("EUR", "Euro", 2)
    make_entity("FR01", "France 01", "FR", "EUR")
    make_calendar()
    make_fiscal_year()
    make_ledger("FR01")
    make_ledger("FR01")
    assert _rows(db_session, "FR01") == 14


def test_c07_ledger_without_year_creates_no_rows_then_year_adds_14(
    db_session, client, make_currency, make_entity, make_calendar, make_fiscal_year, make_ledger
):
    make_currency("EUR", "Euro", 2)
    make_entity("FR01", "France 01", "FR", "EUR")
    make_calendar()
    make_ledger("FR01")
    assert _rows(db_session, "FR01") == 0
    assert make_fiscal_year(initial_status="OPEN").status_code == 201
    assert _rows(db_session, "FR01") == 14
    sts = client.get("/legal-entities/FR01/period-statuses").json()
    assert {s["status"] for s in sts} == {"OPEN"}


def test_c07_new_year_only_for_entities_using_the_calendar(
    db_session, client, make_currency, make_entity, make_calendar, make_fiscal_year, make_ledger
):
    make_currency("EUR", "Euro", 2)
    make_entity("FR01", "France 01", "FR", "EUR")
    make_entity("FR02", "France 02", "FR", "EUR")
    make_entity("BE01", "Belgique", "BE", "EUR")
    make_calendar("JUL-JUN")
    make_calendar("CAL-B", "Année civile")
    make_ledger("FR01", "JUL-JUN")
    make_ledger("FR02", "CAL-B")
    assert make_fiscal_year("JUL-JUN", "2026-07-01").status_code == 201
    assert (_rows(db_session, "FR01"), _rows(db_session, "FR02"), _rows(db_session, "BE01")) == (
        14, 0, 0)
    assert make_fiscal_year("CAL-B", "2026-01-01", name="2026").status_code == 201
    assert (_rows(db_session, "FR01"), _rows(db_session, "FR02"), _rows(db_session, "BE01")) == (
        14, 14, 0)
    cal_of = {s["calendar"] for s in client.get("/legal-entities/FR02/period-statuses").json()}
    assert cal_of == {"CAL-B"}


def test_c07_two_calendars_posting_check_uses_only_its_own(
    client, make_currency, make_entity, make_calendar, make_fiscal_year, make_ledger,
    set_status, posting_check
):
    make_currency("EUR", "Euro", 2)
    make_entity("FR01", "France 01", "FR", "EUR")
    make_entity("FR02", "France 02", "FR", "EUR")
    make_calendar("JUL-JUN")
    make_calendar("CAL-B", "Année civile")
    make_ledger("FR01", "JUL-JUN")
    make_ledger("FR02", "CAL-B")
    # JUL-JUN : exercice 2026-2027 ; CAL-B : exercice civil 2025 (autre période de dates).
    assert make_fiscal_year("JUL-JUN", "2026-07-01", initial_status="OPEN").status_code == 201
    assert make_fiscal_year("CAL-B", "2026-01-01", name="2026", initial_status="OPEN").status_code == 201

    # 2026-03-15 : couvert uniquement par CAL-B. FR02 OK ; FR01 n'a pas d'exercice -> RG-03.
    assert posting_check("FR02", "2026-03-15").status_code == 200
    assert_error(posting_check("FR01", "2026-03-15"), 422, "RG-03")
    # 2026-09-15 : couvert par les deux calendriers ; chacun répond selon le sien.
    r1, r2 = posting_check("FR01", "2026-09-15"), posting_check("FR02", "2026-09-15")
    assert r1.status_code == r2.status_code == 200
    assert r1.json()["calendar"] == "JUL-JUN" and r2.json()["calendar"] == "CAL-B"
    # Fermer la période de FR01 (JUL-JUN) ne touche pas FR02 ; et inversement.
    assert set_status("FR01", 3, "CLOSED").status_code == 200  # sept. 2026 = période 3
    assert_error(posting_check("FR01", "2026-09-15"), 422, "RG-12")
    assert posting_check("FR02", "2026-09-15").status_code == 200


def test_c07_period_open_in_other_calendar_does_not_open_mine(
    client, make_currency, make_entity, make_calendar, make_fiscal_year, make_ledger,
    posting_check
):
    make_currency("EUR", "Euro", 2)
    make_entity("FR01", "France 01", "FR", "EUR")
    make_entity("FR02", "France 02", "FR", "EUR")
    make_calendar("JUL-JUN")
    make_calendar("CAL-B", "Année civile")
    make_ledger("FR01", "JUL-JUN")
    make_ledger("FR02", "CAL-B")
    # FR01 : exercice JUL-JUN créé OPEN puis ON_HOLD par défaut du ledger si créé avant ?
    assert make_fiscal_year("JUL-JUN", "2026-07-01", initial_status="ON_HOLD").status_code == 201
    assert make_fiscal_year("CAL-B", "2026-01-01", name="2026", initial_status="OPEN").status_code == 201
    assert_error(posting_check("FR01", "2026-09-15"), 422, "RG-12")
    assert posting_check("FR02", "2026-09-15").status_code == 200


def test_c07_entity_without_ledger_posting_check_rg03(
    client, make_currency, make_entity, make_calendar, make_fiscal_year, posting_check
):
    make_currency("EUR", "Euro", 2)
    make_entity("FR01", "France 01", "FR", "EUR")
    make_calendar()
    assert make_fiscal_year(initial_status="OPEN").status_code == 201
    r = posting_check("FR01", "2026-09-15")
    assert_error(r, 422, "RG-03")
    assert "ledger" in r.json()["errors"][0]["message"].lower() or \
        "paramétrage" in r.json()["errors"][0]["message"].lower()


def test_c07_ledger_default_on_hold_then_open_allows_posting(
    client, make_currency, make_entity, make_calendar, make_fiscal_year, make_ledger,
    set_status, posting_check
):
    make_currency("EUR", "Euro", 2)
    make_entity("FR01", "France 01", "FR", "EUR")
    make_calendar()
    make_fiscal_year(initial_status="OPEN")
    make_ledger("FR01")  # lignes ON_HOLD créées après l'exercice
    assert_error(posting_check("FR01", "2026-09-15"), 422, "RG-12")
    assert set_status("FR01", 3, "OPEN").status_code == 200
    assert posting_check("FR01", "2026-09-15").status_code == 200
