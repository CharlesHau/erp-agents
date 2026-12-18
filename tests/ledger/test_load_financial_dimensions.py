import pytest
from sqlalchemy import func, select

from app.core.errors import BusinessRuleViolation, BusinessRuleViolations
from app.modules.ledger.models import (
    AccountDimensionRule,
    DimensionValue,
    DimensionValueLegalEntity,
    FinancialDimension,
)
from app.modules.ledger.services import load_financial_dimensions
from tests.ledger.csv_helpers import REF, copy_ref, edit_csv, read_csv as csv_rows


def _counts(s):
    return tuple(
        s.scalar(select(func.count()).select_from(m))
        for m in (FinancialDimension, DimensionValue, DimensionValueLegalEntity,
                  AccountDimensionRule)
    )


def _codes(exc):
    e = exc.value
    return [x.code for x in e.violations] if hasattr(e, "violations") else [e.code]


def _count_values(client, dim):
    return len(client.get(f"/financial-dimensions/{dim}/values").json())


def test_c01_first_load_counts(db_session, client, loaded_dimensions):
    s = loaded_dimensions
    assert s["financial_dimensions"] == {"created": 6, "updated": 0, "unchanged": 0}
    assert s["entity_authorizations"]["created"] == 33
    assert s["account_dimension_rules"] == {"created": 1008, "updated": 0, "unchanged": 0}
    assert s["entity_authorization_divergences"] == []
    assert _counts(db_session) == (6, 13 + 7 + 19 + 10 + 6 + 40, 33, 1008)
    expected = {"Agence": 13, "LigneService": 7, "TypeMission": 19, "NatureFlux": 10,
                "Interco": 6, "NatureReporting": 40}
    for dim, n in expected.items():
        assert _count_values(client, dim) == n, dim
    headers = db_session.scalar(
        select(func.count()).select_from(DimensionValue).where(DimensionValue.is_header))
    assert headers == 7


def test_c01_dimensions_in_structure_order(client, loaded_dimensions):
    r = client.get("/financial-dimensions")
    assert r.status_code == 200
    body = r.json()
    assert [d["code"] for d in body] == [r["code"] for r in sorted(
        csv_rows("dimensions.csv"), key=lambda r: int(r["order"]))]
    assert [d["display_order"] for d in body] == [1, 2, 3, 4, 5, 6]
    assert {d["code"]: d["value_count"] for d in body}["Agence"] == 13


def test_c01_nature_reporting_synchronised(client, loaded_dimensions):
    vals = {v["value"]: v for v in client.get("/financial-dimensions/NatureReporting/values").json()}
    nat = {r["value"]: {"name": r["name"], "is_header": r["is_header"] == "True"}
           for r in csv_rows("dim_nature_reporting.csv")}
    assert len(vals) == len(nat) == 40
    assert set(vals) == set(nat)
    for code, n in nat.items():
        assert vals[code]["name"] == n["name"]
        assert vals[code]["is_header"] == n["is_header"]


def test_c01_second_load_unchanged(db_session, loaded_dimensions):
    before = _counts(db_session)
    again = load_financial_dimensions(db_session, "PCG-CABINET", REF)
    assert again["financial_dimensions"] == {"created": 0, "updated": 0, "unchanged": 6}
    assert again["dimension_values"] == {"created": 0, "updated": 0, "unchanged": 95}
    assert again["entity_authorizations"]["created"] == 0
    assert again["entity_authorizations"]["updated"] == 0
    assert again["account_dimension_rules"] == {"created": 0, "updated": 0, "unchanged": 1008}
    assert again["entity_authorization_divergences"] == []
    assert _counts(db_session) == before


def test_c01_value_attributes_and_defaults(client, loaded_dimensions):
    co_ten = client.get("/financial-dimensions/TypeMission/values/CO_TEN").json()
    assert co_ten["derived_value"] == "CO"
    assert co_ten["attributes"]["revenue_account"] == "706100"
    assert "derived_service_line" not in co_ten["attributes"]
    interco = {v["value"]: v for v in client.get("/financial-dimensions/Interco/values").json()}
    assert [k for k, v in interco.items() if v["is_default"]] == ["999"]
    par = client.get("/financial-dimensions/Agence/values/PAR").json()
    assert par["legal_entities"] == ["FR01"]
    assert "role" in par["attributes"]


def test_c01_deactivated_value_stays_deactivated_after_reload(db_session, client, loaded_dimensions):
    r = client.patch("/financial-dimensions/Agence/values/PAR", json={"is_active": False})
    assert r.status_code == 200
    load_financial_dimensions(db_session, "PCG-CABINET", REF)
    assert client.get("/financial-dimensions/Agence/values/PAR").json()["is_active"] is False


def test_c02_no_entities_ref_unknown_nothing_written(db_session, loaded_chart):
    before = _counts(db_session)
    with pytest.raises(BusinessRuleViolations) as exc:
        load_financial_dimensions(db_session, "PCG-CABINET", REF)
    assert set(_codes(exc)) == {"REF-UNKNOWN"}
    assert _counts(db_session) == before == (0, 0, 0, 0)


def test_c02_one_entity_missing_one_error_per_entity_nothing_written(
    db_session, client, five_entities, loaded_chart
):
    from app.modules.foundation.models import LegalEntity

    ent = db_session.scalar(select(LegalEntity).where(LegalEntity.code == "LU01"))
    db_session.delete(ent)
    db_session.flush()
    with pytest.raises(BusinessRuleViolations) as exc:
        load_financial_dimensions(db_session, "PCG-CABINET", REF)
    errs = exc.value.violations
    assert errs and all(e.code == "REF-UNKNOWN" for e in errs)
    assert any("LU01" in e.message for e in errs)
    assert _counts(db_session) == (0, 0, 0, 0)


def test_c02_chart_not_loaded_ref_unknown(db_session, five_entities):
    with pytest.raises((BusinessRuleViolation, BusinessRuleViolations)) as exc:
        load_financial_dimensions(db_session, "PCG-CABINET", REF)
    assert _codes(exc) == ["REF-UNKNOWN"]
    assert _counts(db_session) == (0, 0, 0, 0)


def test_c02_empty_chart_ref_unknown(db_session, client, five_entities):
    assert client.post("/charts-of-accounts", json={"code": "PCG-CABINET", "name": "vide"}
                       ).status_code == 201
    with pytest.raises((BusinessRuleViolation, BusinessRuleViolations)) as exc:
        load_financial_dimensions(db_session, "PCG-CABINET", REF)
    assert _codes(exc) == ["REF-UNKNOWN"]
    assert _counts(db_session) == (0, 0, 0, 0)


def test_c02_unknown_chart_code(db_session, five_entities, loaded_chart):
    with pytest.raises((BusinessRuleViolation, BusinessRuleViolations)) as exc:
        load_financial_dimensions(db_session, "AUTRE", REF)
    assert _codes(exc) == ["REF-UNKNOWN"]


def test_c10_every_account_has_exactly_six_rules(db_session, loaded_dimensions):
    rows = db_session.execute(
        select(AccountDimensionRule.main_account_id, func.count())
        .group_by(AccountDimensionRule.main_account_id)
    ).all()
    assert len(rows) == 168
    assert {n for _, n in rows} == {6}


def test_r7_agency_home_entity_must_be_authorized(db_session, five_entities, loaded_chart,
                                                  tmp_path):
    ref = copy_ref(tmp_path)

    def bru_only_fr01(rows):  # dim_agence.csv garde BRU -> BE01
        for r in rows:
            if (r["dimension"], r["value"]) == ("Agence", "BRU"):
                r["legal_entity"] = "FR01"

    edit_csv(ref / "dimension_value_entities.csv", bru_only_fr01)
    before = _counts(db_session)
    with pytest.raises(BusinessRuleViolations) as exc:
        load_financial_dimensions(db_session, "PCG-CABINET", ref)
    errors = exc.value.violations
    assert any(e.code == "REF-INVALID" and e.field == "legal_entity"
               and e.message.startswith("[agence BRU]") for e in errors)
    assert _counts(db_session) == before == (0, 0, 0, 0)
