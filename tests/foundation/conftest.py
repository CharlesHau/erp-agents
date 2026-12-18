import pytest


def assert_error(resp, status, code, field=None):
    """Check HTTP status, ADR-001 body shape and first error code."""
    assert resp.status_code == status, resp.text
    body = resp.json()
    assert set(body) == {"errors"}
    assert isinstance(body["errors"], list) and body["errors"]
    err = body["errors"][0]
    assert set(err) == {"code", "message", "field"}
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
