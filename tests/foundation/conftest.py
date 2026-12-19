import pytest


def assert_error(resp, status, code, field=None):
    """Check HTTP status, ADR-001 body shape and first error code."""
    assert resp.status_code == status, resp.text
    body = resp.json()
    assert set(body) == {"errors"}
    assert isinstance(body["errors"], list) and body["errors"]
    err = body["errors"][0]
    # T-018 : `line_number` et `voucher_group` sont des champs facultatifs (additifs).
    assert {"code", "message", "field"} <= set(err) <= {
        "code", "message", "field", "line_number", "voucher_group"}
    assert err["code"] == code
    assert isinstance(err["message"], str) and err["message"]
    if field is not None:
        assert err["field"] == field


@pytest.fixture
def make_currency(client):
    def _make(code, name="Devise", decimals=2):
        r = client.post("/currencies", json={"code": code, "name": name, "decimals": decimals})
        assert r.status_code == 201, r.text
        return r.json()

    return _make


@pytest.fixture
def eur_chf(make_currency):
    make_currency("EUR", "Euro", 2)
    make_currency("CHF", "Franc suisse", 2)


@pytest.fixture
def make_rate(client):
    def _make(a, b, valid_from, rate, rate_type=None):
        body = {"from_currency": a, "to_currency": b, "valid_from": valid_from, "rate": rate}
        if rate_type:
            body["rate_type"] = rate_type
        return client.post("/exchange-rates", json=body)

    return _make


@pytest.fixture
def lookup(client):
    def _lookup(a, b, on_date, rate_type=None):
        params = {"from_currency": a, "to_currency": b, "on_date": on_date}
        if rate_type:
            params["rate_type"] = rate_type
        return client.get("/exchange-rates/lookup", params=params)

    return _lookup


@pytest.fixture
def make_entity(client):
    """Create a legal entity through the API; returns the JSON body (asserts 201)."""

    def _make(code, name="Entité", country_code="FR", accounting_currency="EUR", **extra):
        body = {
            "code": code,
            "name": name,
            "country_code": country_code,
            "accounting_currency": accounting_currency,
            **extra,
        }
        r = client.post("/legal-entities", json=body)
        assert r.status_code == 201, r.text
        return r.json()

    return _make


@pytest.fixture
def make_calendar(client):
    """Create a fiscal calendar through the API; returns the raw response (caller asserts)."""

    def _make(code="JUL-JUN", name="Juillet-Juin"):
        return client.post("/fiscal-calendars", json={"code": code, "name": name})

    return _make


@pytest.fixture
def make_fiscal_year(client):
    """Create a fiscal year through the API; returns the raw response (caller asserts)."""

    def _make(calendar="JUL-JUN", start_date="2026-07-01", name=None, initial_status=None):
        body = {"start_date": start_date}
        if name is not None:
            body["name"] = name
        if initial_status is not None:
            body["initial_status"] = initial_status
        return client.post(f"/fiscal-calendars/{calendar}/years", json=body)

    return _make


@pytest.fixture
def set_status(client):
    def _set(entity, number, status, calendar="JUL-JUN", year="2026-2027"):
        return client.patch(
            f"/legal-entities/{entity}/period-statuses/{calendar}/{year}/{number}",
            json={"status": status},
        )

    return _set


@pytest.fixture
def posting_check(client):
    def _check(entity, on_date):
        return client.get(f"/legal-entities/{entity}/posting-check", params={"on_date": on_date})

    return _check


@pytest.fixture
def make_ledger(client):
    """Create the ledger of an entity through the API (ADR-003), creating the chart of
    accounts on first use. The ledger creation adds ON_HOLD rows for the calendar's periods."""

    def _make(entity, calendar="JUL-JUN", chart="PCG-CABINET"):
        if client.get(f"/charts-of-accounts/{chart}").status_code == 404:
            r = client.post("/charts-of-accounts", json={"code": chart, "name": "Plan de test"})
            assert r.status_code == 201, r.text
            # Un ledger exige un plan qui contient au moins un compte (T-012).
            r = client.post(f"/charts-of-accounts/{chart}/main-accounts", json={"account_number": "530000", "name": "Caisse", "account_type": "ASSET"})
            assert r.status_code == 201, r.text
        r = client.put(
            f"/legal-entities/{entity}/ledger",
            json={"chart_of_accounts": chart, "fiscal_calendar": calendar},
        )
        assert r.status_code in (200, 201), r.text
        return r.json()

    return _make


@pytest.fixture
def fr01_fy2026(make_currency, make_entity, make_calendar, make_fiscal_year, make_ledger):
    """FR01 (EUR) with calendar JUL-JUN, its ledger and fiscal year 2026-2027, all periods OPEN."""
    make_currency("EUR", "Euro", 2)
    make_entity("FR01", "France 01", "FR", "EUR")
    assert make_calendar().status_code == 201
    make_ledger("FR01")
    r = make_fiscal_year()
    assert r.status_code == 201, r.text
    return r.json()
