from datetime import date
from decimal import Decimal

import pytest

from app.core.errors import BusinessRuleViolation
from app.modules.foundation import services as s
from tests.foundation.conftest import assert_error


# --- Critère 6 : création de taux -------------------------------------------

def test_c06_create_rate_201(eur_chf, make_rate):
    r = make_rate("EUR", "CHF", "2026-07-01", "0.9350")
    assert r.status_code == 201
    assert r.json() == {
        "from_currency": "EUR",
        "to_currency": "CHF",
        "rate_type": "DEFAULT",
        "valid_from": "2026-07-01",
        "rate": "0.9350000000",
    }


def test_c06_lowercase_codes_normalized(eur_chf, make_rate):
    r = make_rate("eur", "chf", "2026-07-01", "0.9350")
    assert r.status_code == 201
    assert (r.json()["from_currency"], r.json()["to_currency"]) == ("EUR", "CHF")


def test_c06_duplicate_rate_409(eur_chf, make_rate):
    assert make_rate("EUR", "CHF", "2026-07-01", "0.9350").status_code == 201
    assert_error(make_rate("EUR", "CHF", "2026-07-01", "0.9350"), 409, "REF-DUPLICATE")


def test_c06_duplicate_even_with_different_value(eur_chf, make_rate):
    make_rate("EUR", "CHF", "2026-07-01", "0.9350")
    assert_error(make_rate("EUR", "CHF", "2026-07-01", "0.9999"), 409, "REF-DUPLICATE")


def test_c06_same_key_other_rate_type_or_date_is_not_duplicate(eur_chf, make_rate):
    make_rate("EUR", "CHF", "2026-07-01", "0.9350")
    assert make_rate("EUR", "CHF", "2026-07-01", "0.9300", "CLOSING").status_code == 201
    assert make_rate("EUR", "CHF", "2026-07-02", "0.9350").status_code == 201


@pytest.mark.parametrize("bad", ["0", "-0.5", 0, -1])
def test_c06_non_positive_rate_422(eur_chf, make_rate, bad):
    assert_error(make_rate("EUR", "CHF", "2026-07-01", bad), 422, "REF-INVALID", "rate")


def test_c06_same_currency_422(eur_chf, make_rate):
    assert_error(make_rate("EUR", "EUR", "2026-07-01", "1"), 422, "REF-INVALID")


def test_c06_unknown_to_currency_422(eur_chf, make_rate):
    assert_error(make_rate("EUR", "USD", "2026-07-01", "1.1"), 422, "REF-UNKNOWN", "to_currency")


def test_c06_unknown_from_currency_422(eur_chf, make_rate):
    assert_error(make_rate("USD", "EUR", "2026-07-01", "1.1"), 422, "REF-UNKNOWN", "from_currency")


def test_c06_malformed_currency_code_in_rate_422(eur_chf, make_rate):
    assert_error(make_rate("EU", "CHF", "2026-07-01", "1.1"), 422, "REF-INVALID")


def test_c06_json_number_rate_kept_exactly(eur_chf, make_rate):
    r = make_rate("EUR", "CHF", "2026-07-01", 0.935)  # nombre JSON, non chaîne
    assert r.status_code == 201
    assert r.json()["rate"] == "0.9350000000"


def test_c06_json_number_rate_no_float_artifact(eur_chf, make_rate):
    r = make_rate("EUR", "CHF", "2026-07-01", 1.1)
    assert r.status_code == 201
    assert r.json()["rate"] == "1.1000000000"


def test_c06_rate_with_10_decimals_accepted(eur_chf, make_rate):
    r = make_rate("EUR", "CHF", "2026-07-01", "0.1234567891")
    assert r.status_code == 201
    assert r.json()["rate"] == "0.1234567891"


def test_c06_rate_with_more_than_10_decimals_rejected_not_rounded(eur_chf, make_rate, client):
    # Comportement implémenté (la fiche ne tranche pas) : refus, jamais d'arrondi silencieux.
    r = make_rate("EUR", "CHF", "2026-07-01", "0.12345678915")
    assert_error(r, 422, "REF-INVALID", "rate")
    assert client.get(
        "/exchange-rates", params={"from_currency": "EUR", "to_currency": "CHF"}
    ).json() == []


def test_c06_rate_beyond_10_integer_digits_rejected_cleanly(eur_chf, make_rate):
    assert_error(make_rate("EUR", "CHF", "2026-07-01", "99999999999"), 422, "REF-INVALID", "rate")


def test_c06_very_small_rate(eur_chf, make_rate):
    r = make_rate("EUR", "CHF", "2026-07-01", "0.0000000001")
    assert r.status_code == 201
    assert r.json()["rate"] == "0.0000000001"


def test_list_rates_sorted_by_valid_from(eur_chf, make_rate, client):
    make_rate("EUR", "CHF", "2026-08-01", "0.94")
    make_rate("EUR", "CHF", "2026-07-01", "0.935")
    make_rate("CHF", "EUR", "2026-07-15", "1.07")  # autre couple : exclu
    r = client.get("/exchange-rates", params={"from_currency": "EUR", "to_currency": "CHF"})
    assert r.status_code == 200
    assert [x["valid_from"] for x in r.json()] == ["2026-07-01", "2026-08-01"]
    assert [x["rate"] for x in r.json()] == ["0.9350000000", "0.9400000000"]


def test_list_rates_unknown_currency_422(eur_chf, client):
    r = client.get("/exchange-rates", params={"from_currency": "EUR", "to_currency": "USD"})
    assert_error(r, 422, "REF-UNKNOWN")


def test_list_rates_without_filter_returns_all(eur_chf, make_rate, client):
    make_rate("EUR", "CHF", "2026-08-01", "0.94")
    make_rate("CHF", "EUR", "2026-07-15", "1.07")
    r = client.get("/exchange-rates")
    assert r.status_code == 200
    assert {(x["from_currency"], x["to_currency"], x["valid_from"]) for x in r.json()} == {
        ("EUR", "CHF", "2026-08-01"),
        ("CHF", "EUR", "2026-07-15"),
    }


def test_list_rates_single_filter(eur_chf, make_rate, client):
    make_rate("EUR", "CHF", "2026-08-01", "0.94")
    make_rate("CHF", "EUR", "2026-07-15", "1.07")
    r = client.get("/exchange-rates", params={"from_currency": "CHF"})
    assert [(x["from_currency"], x["to_currency"]) for x in r.json()] == [("CHF", "EUR")]
    r = client.get("/exchange-rates", params={"to_currency": "CHF"})
    assert [(x["from_currency"], x["to_currency"]) for x in r.json()] == [("EUR", "CHF")]


# --- Critères 7 à 9 + RG-05 : lookup ----------------------------------------

@pytest.fixture
def two_rates(eur_chf, make_rate):
    make_rate("EUR", "CHF", "2026-07-01", "0.9350")
    make_rate("EUR", "CHF", "2026-08-01", "0.9400")


@pytest.mark.parametrize(
    "on_date, expected",
    [
        ("2026-07-15", "0.9350000000"),
        ("2026-08-01", "0.9400000000"),
        ("2026-12-31", "0.9400000000"),
        ("2026-07-01", "0.9350000000"),  # premier jour de validité
        ("2026-07-31", "0.9350000000"),  # veille du changement
    ],
)
def test_c07_lookup_in_force(two_rates, lookup, on_date, expected):
    r = lookup("EUR", "CHF", on_date)
    assert r.status_code == 200
    assert r.json()["rate"] == expected


def test_c07_lookup_response_shape(two_rates, lookup):
    assert lookup("EUR", "CHF", "2026-07-15").json() == {
        "from_currency": "EUR",
        "to_currency": "CHF",
        "rate_type": "DEFAULT",
        "on_date": "2026-07-15",
        "rate": "0.9350000000",
    }


def test_c07_rg05_lookup_before_first_rate_rejected(two_rates, lookup):
    assert_error(lookup("EUR", "CHF", "2026-06-30"), 422, "RG-05")


def test_rg05_no_rate_at_all_rejected(eur_chf, lookup):
    assert_error(lookup("EUR", "CHF", "2026-07-01"), 422, "RG-05")


def test_rg05_other_rate_type_not_used(two_rates, lookup):
    assert_error(lookup("EUR", "CHF", "2026-07-15", "CLOSING"), 422, "RG-05")


def test_rg05_rate_type_selects_its_own_series(two_rates, make_rate, lookup):
    make_rate("EUR", "CHF", "2026-07-01", "0.9000", "CLOSING")
    assert lookup("EUR", "CHF", "2026-07-15", "closing").json()["rate"] == "0.9000000000"
    assert lookup("EUR", "CHF", "2026-07-15").json()["rate"] == "0.9350000000"


def test_rg05_lookup_unknown_currency_422_ref_unknown(eur_chf, lookup):
    assert_error(lookup("EUR", "USD", "2026-07-15"), 422, "REF-UNKNOWN")


def test_rg05_lookup_missing_param_422(eur_chf, client):
    r = client.get("/exchange-rates/lookup", params={"from_currency": "EUR", "to_currency": "CHF"})
    assert r.status_code == 422


def test_c08_inverse_rate_rounded_10_decimals(eur_chf, make_rate, lookup):
    make_rate("EUR", "CHF", "2026-07-01", "0.9350")
    r = lookup("CHF", "EUR", "2026-07-15")
    assert r.status_code == 200
    assert r.json()["rate"] == "1.0695187166"


def test_rg05_inverse_respects_date(eur_chf, make_rate, lookup):
    make_rate("EUR", "CHF", "2026-07-01", "0.9350")
    assert_error(lookup("CHF", "EUR", "2026-06-30"), 422, "RG-05")


def test_rg05_inverse_rounding_half_up(eur_chf, make_rate, lookup):
    # 1 / 8 = 0.125 ; 1 / 1.6 = 0.625 ; cas exact : 1/ 3 -> 0.3333333333
    make_rate("EUR", "CHF", "2026-07-01", "3")
    assert lookup("CHF", "EUR", "2026-07-15").json()["rate"] == "0.3333333333"
    make_rate("EUR", "CHF", "2026-08-01", "6")
    assert lookup("CHF", "EUR", "2026-08-15").json()["rate"] == "0.1666666667"  # HALF_UP


def test_c09_direct_has_priority_over_inverse(eur_chf, make_rate, lookup):
    make_rate("EUR", "CHF", "2026-07-01", "0.9350")
    make_rate("CHF", "EUR", "2026-08-01", "1.0700")
    r = lookup("EUR", "CHF", "2026-08-15")
    assert r.json()["rate"] == "0.9350000000"


def test_rg05_direct_priority_even_if_inverse_is_more_recent_and_exact(eur_chf, make_rate, lookup):
    make_rate("EUR", "CHF", "2026-01-01", "0.9000")
    make_rate("CHF", "EUR", "2026-08-15", "1.1000")
    assert lookup("EUR", "CHF", "2026-08-15").json()["rate"] == "0.9000000000"


def test_rg05_inverse_used_when_direct_starts_later(eur_chf, make_rate, lookup):
    make_rate("EUR", "CHF", "2026-09-01", "0.9500")
    make_rate("CHF", "EUR", "2026-07-01", "1.0700")
    assert lookup("EUR", "CHF", "2026-08-01").json()["rate"] == "0.9345794393"  # 1/1.07


def test_rg05_same_currency_via_api_no_rate_needed(eur_chf, lookup):
    r = lookup("EUR", "EUR", "2026-07-15")
    assert r.status_code == 200
    assert Decimal(r.json()["rate"]) == Decimal("1")


def test_rg05_same_currency_unknown_still_rejected(client, lookup):
    assert_error(lookup("EUR", "EUR", "2026-07-15"), 422, "REF-UNKNOWN")


# --- Critères 10 et 11 : get_rate en service (Decimal) ----------------------

@pytest.fixture
def cur(db_session):
    s.create_currency(db_session, "eur", "Euro", 2)
    s.create_currency(db_session, "CHF", "Franc", 2)
    return db_session


def test_c10_get_rate_same_currency_is_one_without_rates(cur):
    r = s.get_rate(cur, "EUR", "EUR", date(2026, 1, 1))
    assert r == Decimal("1")
    assert isinstance(r, Decimal)


def test_c11_get_rate_returns_decimal(cur):
    s.create_exchange_rate(cur, "EUR", "CHF", date(2026, 7, 1), Decimal("0.9350"))
    r = s.get_rate(cur, "EUR", "CHF", date(2026, 7, 15))
    assert isinstance(r, Decimal)
    assert r == Decimal("0.935")


def test_c11_inverse_is_decimal_exact(cur):
    s.create_exchange_rate(cur, "EUR", "CHF", date(2026, 7, 1), Decimal("0.9350"))
    r = s.get_rate(cur, "CHF", "EUR", date(2026, 7, 15))
    assert isinstance(r, Decimal)
    assert r == Decimal("1.0695187166")


def test_c11_service_refuses_float_rate(cur):
    with pytest.raises(TypeError):
        s.create_exchange_rate(cur, "EUR", "CHF", date(2026, 7, 1), 0.935)


def test_c11_api_rate_is_json_string(eur_chf, make_rate):
    assert isinstance(make_rate("EUR", "CHF", "2026-07-01", "0.935").json()["rate"], str)


def test_rg05_get_rate_raises_violation_422(cur):
    with pytest.raises(BusinessRuleViolation) as e:
        s.get_rate(cur, "EUR", "CHF", date(2026, 7, 1))
    assert e.value.code == "RG-05"
    assert e.value.status_code == 422


def test_rg05_get_rate_exact_change_date_and_day_before(cur):
    s.create_exchange_rate(cur, "EUR", "CHF", date(2026, 7, 1), Decimal("0.9350"))
    s.create_exchange_rate(cur, "EUR", "CHF", date(2026, 8, 1), Decimal("0.9400"))
    assert s.get_rate(cur, "EUR", "CHF", date(2026, 7, 31)) == Decimal("0.935")
    assert s.get_rate(cur, "EUR", "CHF", date(2026, 8, 1)) == Decimal("0.94")


def test_rg05_get_rate_unknown_currency_ref_unknown(cur):
    with pytest.raises(BusinessRuleViolation) as e:
        s.get_rate(cur, "EUR", "USD", date(2026, 7, 1))
    assert e.value.code == "REF-UNKNOWN"
