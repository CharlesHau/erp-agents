import pytest

from tests.foundation.conftest import assert_error


def test_c01_create_currency_lowercase_code_normalized(client):
    # Étant donné aucune devise / Quand on crée "eur" / Alors 201 et code EUR
    r = client.post("/currencies", json={"code": "eur", "name": "Euro", "decimals": 2})
    assert r.status_code == 201
    assert r.json() == {"code": "EUR", "name": "Euro", "decimals": 2}
    assert "id" not in r.json()


def test_c01_zero_decimal_currency_accepted(client):
    r = client.post("/currencies", json={"code": "JPY", "name": "Yen", "decimals": 0})
    assert r.status_code == 201
    assert r.json()["decimals"] == 0


def test_c01_max_decimals_6_accepted(client):
    r = client.post("/currencies", json={"code": "BTC", "name": "Bitcoin", "decimals": 6})
    assert r.status_code == 201


def test_c01_default_decimals_is_2(client):
    r = client.post("/currencies", json={"code": "USD", "name": "Dollar"})
    assert r.status_code == 201
    assert r.json()["decimals"] == 2


def test_c02_duplicate_currency_409(client, make_currency):
    make_currency("EUR", "Euro")
    r = client.post("/currencies", json={"code": "EUR", "name": "Euro bis", "decimals": 2})
    assert_error(r, 409, "REF-DUPLICATE")


def test_c02_duplicate_case_insensitive(client, make_currency):
    make_currency("EUR", "Euro")
    r = client.post("/currencies", json={"code": "eur", "name": "Euro bis", "decimals": 2})
    assert_error(r, 409, "REF-DUPLICATE")


@pytest.mark.parametrize(
    "payload, field",
    [
        ({"code": "EU", "name": "x", "decimals": 2}, "code"),
        ({"code": "EURO", "name": "x", "decimals": 2}, "code"),
        ({"code": "E1R", "name": "x", "decimals": 2}, "code"),
        ({"code": "", "name": "x", "decimals": 2}, "code"),
        ({"code": "EUR", "name": "x", "decimals": 7}, "decimals"),
        ({"code": "EUR", "name": "x", "decimals": -1}, "decimals"),
    ],
)
def test_c03_invalid_currency_422(client, payload, field):
    r = client.post("/currencies", json=payload)
    assert_error(r, 422, "REF-INVALID", field)


def test_c03_invalid_currency_not_persisted(client):
    client.post("/currencies", json={"code": "EU", "name": "x", "decimals": 2})
    assert client.get("/currencies").json() == []


def test_c04_read_unknown_currency_404(client):
    assert_error(client.get("/currencies/XXX"), 404, "REF-NOT-FOUND")


def test_c04_read_existing_currency_case_insensitive(client, make_currency):
    make_currency("EUR", "Euro")
    r = client.get("/currencies/eur")
    assert r.status_code == 200
    assert r.json()["code"] == "EUR"


def test_c04_patch_unknown_currency_404(client):
    r = client.patch("/currencies/XXX", json={"name": "x"})
    assert_error(r, 404, "REF-NOT-FOUND")


def test_c05_patch_name_changes_label(client, make_currency):
    make_currency("EUR", "Euro")
    r = client.patch("/currencies/EUR", json={"name": "Euro (zone euro)"})
    assert r.status_code == 200
    assert r.json() == {"code": "EUR", "name": "Euro (zone euro)", "decimals": 2}
    assert client.get("/currencies/EUR").json()["name"] == "Euro (zone euro)"


def test_c05_patch_decimals_never_applied(client, make_currency):
    make_currency("EUR", "Euro", 2)
    r = client.patch("/currencies/EUR", json={"name": "Nouveau", "decimals": 3})
    assert_error(r, 422, "REF-INVALID", "decimals")
    after = client.get("/currencies/EUR").json()
    assert after["decimals"] == 2
    assert after["name"] == "Euro"  # refus global : rien n'est appliqué


def test_c05_patch_blank_name_rejected(client, make_currency):
    make_currency("EUR", "Euro")
    r = client.patch("/currencies/EUR", json={"name": "   "})
    assert_error(r, 422, "REF-INVALID", "name")
    assert client.get("/currencies/EUR").json()["name"] == "Euro"


def test_list_currencies_sorted_by_code(client, make_currency):
    for code in ("USD", "CHF", "EUR"):
        make_currency(code)
    assert [c["code"] for c in client.get("/currencies").json()] == ["CHF", "EUR", "USD"]


def test_list_currencies_empty(client):
    r = client.get("/currencies")
    assert r.status_code == 200
    assert r.json() == []
