import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.modules.ledger.models import ChartOfAccounts, MainAccount, ReportingNature
from tests.ledger.conftest import assert_error

URL = "/charts-of-accounts/PCG-CABINET/main-accounts"


def payload(**over):
    body = {
        "account_number": "609999",
        "name": "Compte de test",
        "account_type": "EXPENSE",
        "reporting_nature": "FI10",
    }
    body.update(over)
    return {k: v for k, v in body.items() if v is not ...}


# --- Critère 3 : lecture et filtres ---------------------------------------------

def test_c03_filter_class_5_sorted(client, loaded_chart):
    r = client.get(URL, params={"account_class": "5"})
    assert r.status_code == 200
    numbers = [a["account_number"] for a in r.json()]
    assert numbers == ["512100", "512200", "512400", "530000", "580000"]


def test_c03_filter_nature_fi10(client, loaded_chart):
    r = client.get(URL, params={"reporting_nature": "FI10"})
    assert [a["account_number"] for a in r.json()] == [
        "606800", "613520", "615610", "626200", "651000"
    ]


def test_c03_unfiltered_sorted_168(client, loaded_chart):
    numbers = [a["account_number"] for a in client.get(URL).json()]
    assert len(numbers) == 168 and numbers == sorted(numbers)


def test_c03_filter_type_and_active(client, loaded_chart):
    stat = client.get(URL, params={"account_type": "STATISTICAL"}).json()
    assert stat and all(a["account_class"] == "8" for a in stat)
    assert client.get(URL, params={"is_active": "false"}).json() == []


def test_c03_filter_unknown_nature_422(client, loaded_chart):
    assert_error(client.get(URL, params={"reporting_nature": "ZZ99"}), 422, "REF-UNKNOWN",
                 "reporting_nature")


def test_c03_filter_invalid_type_422(client, loaded_chart):
    assert_error(client.get(URL, params={"account_type": "FOO"}), 422, "REF-INVALID",
                 "account_type")


def test_c03_read_unknown_account_404(client, loaded_chart):
    assert_error(client.get(f"{URL}/999999"), 404, "REF-NOT-FOUND")


def test_c03_read_unknown_chart_404(client, loaded_chart):
    assert_error(client.get("/charts-of-accounts/XXX/main-accounts"), 404, "REF-NOT-FOUND")


def test_c03_read_account(client, loaded_chart):
    a = client.get(f"{URL}/512100").json()
    assert a["chart_of_accounts"] == "PCG-CABINET" and a["is_bank"] is True


# --- Charts -----------------------------------------------------------------------

def test_chart_crud_and_count(client, loaded_chart):
    r = client.get("/charts-of-accounts/PCG-CABINET")
    assert r.status_code == 200 and r.json()["account_count"] == 168
    assert client.post("/charts-of-accounts", json={"code": "AUTRE", "name": "x"}).status_code == 201
    assert_error(client.post("/charts-of-accounts", json={"code": "autre", "name": "y"}), 409,
                 "REF-DUPLICATE")
    assert client.get("/charts-of-accounts/AUTRE").json()["account_count"] == 0
    assert {c["code"] for c in client.get("/charts-of-accounts").json()} == {"PCG-CABINET", "AUTRE"}
    assert_error(client.get("/charts-of-accounts/NOPE"), 404, "REF-NOT-FOUND")


def test_chart_invalid_code(client):
    assert_error(client.post("/charts-of-accounts", json={"code": "X" * 21, "name": "x"}), 422,
                 "REF-INVALID", "code")


def test_account_number_unique_per_chart_not_global(client, loaded_chart):
    client.post("/charts-of-accounts", json={"code": "AUTRE", "name": "x"})
    r = client.post("/charts-of-accounts/AUTRE/main-accounts", json=payload(account_number="606800"))
    assert r.status_code == 201, r.text


# --- Critère 4 : création ----------------------------------------------------------

def test_c04_create_valid_expense(client, loaded_chart):
    r = client.post(URL, json=payload())
    assert r.status_code == 201, r.text
    a = r.json()
    assert a["account_class"] == "6" and a["is_statistical"] is False
    assert a["reporting_nature"] == "FI10" and a["allow_manual_entry"] is True
    assert a["is_bank"] is a["is_fixed_asset"] is a["requires_reversal_date"] is False
    assert a["must_be_zero_at_closing"] is a["is_control_account"] is False
    assert client.get(f"{URL}/609999").status_code == 200


def test_c04_create_valid_asset_without_nature(client, loaded_chart):
    r = client.post(URL, json=payload(account_number="199999", account_type="ASSET",
                                      reporting_nature=None))
    assert r.status_code == 201, r.text
    assert r.json()["reporting_nature"] is None


def test_c04_create_valid_statistical_with_he_nature_and_without(client, loaded_chart):
    r = client.post(URL, json=payload(account_number="890001", account_type="STATISTICAL",
                                      reporting_nature="HE01"))
    assert r.status_code == 201, r.text
    assert r.json()["is_statistical"] is True
    r = client.post(URL, json=payload(account_number="890002", account_type="STATISTICAL",
                                      reporting_nature=None))
    assert r.status_code == 201, r.text


def test_c04_expense_without_nature(client, loaded_chart):
    assert_error(client.post(URL, json=payload(reporting_nature=None)), 422, "REF-INVALID",
                 "reporting_nature")


def test_c04_revenue_without_nature(client, loaded_chart):
    assert_error(client.post(URL, json=payload(account_type="REVENUE", reporting_nature=None)),
                 422, "REF-INVALID", "reporting_nature")


@pytest.mark.parametrize("typ", ["ASSET", "LIABILITY", "ASSET_LIABILITY", "EQUITY"])
def test_c04_balance_sheet_type_with_nature(client, loaded_chart, typ):
    assert_error(client.post(URL, json=payload(account_number="199999", account_type=typ,
                                               reporting_nature="FI10")),
                 422, "REF-INVALID", "reporting_nature")


def test_c04_class8_not_statistical(client, loaded_chart):
    assert_error(client.post(URL, json=payload(account_number="899999")), 422, "REF-INVALID",
                 "account_type")


def test_c04_statistical_outside_class8(client, loaded_chart):
    assert_error(client.post(URL, json=payload(account_type="STATISTICAL",
                                               reporting_nature="HE01")),
                 422, "REF-INVALID", "account_type")


def test_c04_expense_with_he01(client, loaded_chart):
    assert_error(client.post(URL, json=payload(reporting_nature="HE01")), 422, "REF-INVALID",
                 "reporting_nature")


def test_c04_statistical_with_fi10(client, loaded_chart):
    assert_error(client.post(URL, json=payload(account_number="890001", account_type="STATISTICAL",
                                               reporting_nature="FI10")),
                 422, "REF-INVALID", "reporting_nature")


@pytest.mark.parametrize("number", ["51210", "51210A", "5121000", "", "ABCDEF", "512 10"])
def test_c04_bad_number(client, loaded_chart, number):
    assert_error(client.post(URL, json=payload(account_number=number)), 422, "REF-INVALID",
                 "account_number")


def test_c04_header_nature(client, loaded_chart):
    assert_error(client.post(URL, json=payload(reporting_nature="CA00", account_type="REVENUE",
                                               account_number="709999")),
                 422, "REF-INVALID", "reporting_nature")


def test_c04_unknown_nature(client, loaded_chart):
    assert_error(client.post(URL, json=payload(reporting_nature="ZZ99")), 422, "REF-UNKNOWN",
                 "reporting_nature")


def test_c04_duplicate_number(client, loaded_chart):
    assert_error(client.post(URL, json=payload(account_number="512100", account_type="ASSET",
                                               reporting_nature=None)), 409, "REF-DUPLICATE")


def test_c04_unknown_account_type(client, loaded_chart):
    assert_error(client.post(URL, json=payload(account_type="FOO")), 422, "REF-INVALID",
                 "account_type")


def test_c04_account_class_and_is_statistical_input_refused(client, loaded_chart):
    r = client.post(URL, json=payload(account_class="6"))
    assert_error(r, 422, "REF-INVALID", "account_class")
    r = client.post(URL, json=payload(is_statistical=False))
    assert_error(r, 422, "REF-INVALID", "is_statistical")


def test_c04_party_group_requires_control_account(client, loaded_chart):
    r = client.post(URL, json=payload(account_number="409999", account_type="LIABILITY",
                                      reporting_nature=None, party_group_code="FRS-FR"))
    assert_error(r, 422, "REF-INVALID", "party_group_code")
    r = client.post(URL, json=payload(account_number="409999", account_type="LIABILITY",
                                      reporting_nature=None, party_group_code="FRS-FR",
                                      is_control_account=True))
    assert r.status_code == 201, r.text
    assert r.json()["party_group_code"] == "FRS-FR"


def test_c04_all_violations_reported_at_once(client, loaded_chart):
    r = client.post(URL, json=payload(account_number="51210", reporting_nature=None))
    assert r.status_code == 422
    fields = {e["field"] for e in r.json()["errors"]}
    assert {"account_number", "reporting_nature"} <= fields


def test_c04_nothing_created_on_error(client, loaded_chart):
    client.post(URL, json=payload(reporting_nature=None))
    assert client.get(f"{URL}/609999").status_code == 404


def test_c04_missing_required_field_pydantic_422(client, loaded_chart):
    assert client.post(URL, json={"name": "x"}).status_code == 422


# --- Critère 5 : PATCH --------------------------------------------------------------

def test_c05_patch_allowed_fields(client, loaded_chart):
    r = client.patch(f"{URL}/512100", json={"name": "Nouveau", "is_active": False,
                                            "allow_manual_entry": True})
    assert r.status_code == 200, r.text
    a = r.json()
    assert (a["name"], a["is_active"], a["allow_manual_entry"]) == ("Nouveau", False, True)
    assert a["account_type"] == "ASSET" and a["is_bank"] is True


@pytest.mark.parametrize("body, field", [
    ({"reporting_nature": "FI10"}, "reporting_nature"),
    ({"account_type": "EXPENSE"}, "account_type"),
    ({"is_bank": False}, "is_bank"),
    ({"account_number": "999999"}, "account_number"),
])
def test_c05_patch_forbidden_field(client, loaded_chart, body, field):
    before = client.get(f"{URL}/706100").json()
    assert_error(client.patch(f"{URL}/706100", json=body), 422, "REF-INVALID", field)
    assert client.get(f"{URL}/706100").json() == before


def test_c05_patch_mixed_has_no_effect(client, loaded_chart):
    before = client.get(f"{URL}/706100").json()
    r = client.patch(f"{URL}/706100", json={"name": "Autre", "reporting_nature": "FI10"})
    assert_error(r, 422, "REF-INVALID", "reporting_nature")
    assert client.get(f"{URL}/706100").json() == before


def test_ctl07_manual_entry_is_configurable_per_account(client, loaded_chart):
    # Paramétrage CTL-07 (décision du 18/12/2026) : on peut bloquer ou autoriser la
    # saisie manuelle compte par compte ; les autres caractéristiques restent intactes.
    before = client.get(f"{URL}/401100").json()
    assert before["allow_manual_entry"] is False
    r = client.patch(f"{URL}/401100", json={"allow_manual_entry": True})
    assert r.status_code == 200, r.text
    after = r.json()
    assert after["allow_manual_entry"] is True
    assert {k: v for k, v in after.items() if k != "allow_manual_entry"} == {
        k: v for k, v in before.items() if k != "allow_manual_entry"}
    r = client.patch(f"{URL}/606400", json={"allow_manual_entry": False})
    assert r.status_code == 200 and r.json()["allow_manual_entry"] is False


def test_c05_patch_blank_name_refused(client, loaded_chart):
    assert_error(client.patch(f"{URL}/706100", json={"name": "  "}), 422, "REF-INVALID", "name")


def test_c05_patch_unknown_account_404(client, loaded_chart):
    assert_error(client.patch(f"{URL}/999999", json={"name": "x"}), 404, "REF-NOT-FOUND")


# --- CHECK en base (contournement du service) -----------------------------------------

def _chart_nature(db_session, code):
    chart = db_session.query(ChartOfAccounts).filter_by(code="PCG-CABINET").one()
    nat = db_session.query(ReportingNature).filter_by(code=code).one()
    return chart, nat


def _raw_insert(db_session, chart, number, cls, typ, nature_id, stat):
    db_session.execute(
        text(
            "INSERT INTO main_account (id, chart_of_accounts_id, account_number, account_class,"
            " name, account_type, reporting_nature_id, is_statistical) VALUES "
            "(gen_random_uuid(), :c, :n, :cl, 'x', :t, :nat, :s)"
        ),
        {"c": chart.id, "n": number, "cl": cls, "t": typ, "nat": nature_id, "s": stat},
    )


def test_db_check_nature_on_asset_account(db_session, loaded_chart):
    chart, nat = _chart_nature(db_session, "FI10")
    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            _raw_insert(db_session, chart, "199998", "1", "ASSET", nat.id, False)


def test_db_check_class8_not_statistical(db_session, loaded_chart):
    chart, _ = _chart_nature(db_session, "FI10")
    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            _raw_insert(db_session, chart, "899998", "8", "ASSET", None, False)


def test_db_check_statistical_outside_class8(db_session, loaded_chart):
    chart, _ = _chart_nature(db_session, "FI10")
    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            _raw_insert(db_session, chart, "199997", "1", "STATISTICAL", None, True)


def test_db_check_bad_number_and_class_mismatch(db_session, loaded_chart):
    chart, _ = _chart_nature(db_session, "FI10")
    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            _raw_insert(db_session, chart, "19999", "1", "ASSET", None, False)
    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            _raw_insert(db_session, chart, "199996", "2", "ASSET", None, False)


def test_db_check_expense_without_nature(db_session, loaded_chart):
    chart, _ = _chart_nature(db_session, "FI10")
    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            _raw_insert(db_session, chart, "699998", "6", "EXPENSE", None, False)


def test_db_valid_raw_insert_works(db_session, loaded_chart):
    """Contrôle du harnais : l'insertion SQL brute valide passe (les rejets ci-dessus
    viennent donc bien des CHECK)."""
    chart, nat = _chart_nature(db_session, "FI10")
    with db_session.begin_nested():
        _raw_insert(db_session, chart, "699997", "6", "EXPENSE", nat.id, False)
    assert db_session.query(MainAccount).filter_by(account_number="699997").count() == 1


def test_db_check_header_with_parent(db_session, loaded_chart):
    ca00 = db_session.query(ReportingNature).filter_by(code="CA00").one()
    ca01 = db_session.query(ReportingNature).filter_by(code="CA01").one()
    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            ca00.parent_id = ca01.id
            db_session.flush()
    db_session.expire_all()
