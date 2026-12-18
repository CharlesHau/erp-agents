import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError

from app.core.errors import BusinessRuleViolation, BusinessRuleViolations
from app.modules.ledger.models import AccountDimensionRule
from app.modules.ledger.services import get_account_rules, load_financial_dimensions
from tests.ledger.conftest import assert_error
from tests.ledger.csv_helpers import copy_ref, edit_csv, read_csv

DIMS = ["Agence", "NatureReporting", "TypeMission", "LigneService", "NatureFlux", "Interco"]


def _rules(client, number):
    r = client.get(f"/charts-of-accounts/PCG-CABINET/main-accounts/{number}/dimension-rules")
    assert r.status_code == 200, r.text
    return {x["dimension"]: (x["rule"], x["value"]) for x in r.json()}


def test_c03_512100(client, loaded_dimensions):
    assert _rules(client, "512100") == {
        "Agence": ("REQUIRED", None), "NatureFlux": ("REQUIRED", None),
        "NatureReporting": ("FORBIDDEN", None), "TypeMission": ("FORBIDDEN", None),
        "LigneService": ("FORBIDDEN", None), "Interco": ("FORBIDDEN", None),
    }


def test_c03_706100(client, loaded_dimensions):
    r = _rules(client, "706100")
    assert r["NatureReporting"] == ("DERIVED", "CA01")
    assert r["TypeMission"] == ("REQUIRED", None)
    assert r["LigneService"] == ("DERIVED_FROM_TYPE_MISSION", None)
    assert r["Interco"] == ("REQUIRED", None)


def test_c03_708800_ligne_service_fixed_at(client, loaded_dimensions):
    assert _rules(client, "708800")["LigneService"] == ("FIXED", "AT")


def test_c03_606100_optional(client, loaded_dimensions):
    r = _rules(client, "606100")
    assert r["LigneService"] == ("OPTIONAL", None)
    assert r["TypeMission"] == ("OPTIONAL", None)


def test_c03_641100_type_mission_forbidden(client, loaded_dimensions):
    assert _rules(client, "641100")["TypeMission"] == ("FORBIDDEN", None)


def test_c03_rules_in_structure_order(client, loaded_dimensions):
    r = client.get("/charts-of-accounts/PCG-CABINET/main-accounts/706100/dimension-rules")
    order = [d["code"] for d in client.get("/financial-dimensions").json()]
    assert [x["dimension"] for x in r.json()] == order
    assert len(order) == 6


def test_c03_filter_nature_flux_required(client, loaded_dimensions):
    r = client.get("/charts-of-accounts/PCG-CABINET/dimension-rules",
                   params={"dimension": "NatureFlux", "rule": "REQUIRED"})
    assert r.status_code == 200
    assert [x["account_number"] for x in r.json()] == ["512100", "512200", "512400", "530000"]


def test_c03_filter_errors(client, loaded_dimensions):
    r = client.get("/charts-of-accounts/PCG-CABINET/dimension-rules", params={"dimension": "Zzz"})
    assert_error(r, 422, "REF-UNKNOWN", "dimension")
    r = client.get("/charts-of-accounts/PCG-CABINET/dimension-rules", params={"rule": "BIDON"})
    assert_error(r, 422, "REF-INVALID", "rule")
    r = client.get("/charts-of-accounts/NOPE/dimension-rules")
    assert r.status_code in (404, 422) and r.json()["errors"][0]["code"].startswith("REF-")
    r = client.get("/charts-of-accounts/PCG-CABINET/main-accounts/999999/dimension-rules")
    assert r.status_code in (404, 422) and r.json()["errors"][0]["code"].startswith("REF-")


def test_c03_rules_are_read_only_through_api(client, loaded_dimensions):
    url = "/charts-of-accounts/PCG-CABINET/main-accounts/706100/dimension-rules"
    for method in ("post", "put", "patch", "delete"):
        assert getattr(client, method)(url).status_code in (404, 405)


def test_c03_every_loaded_rule_matches_csv(db_session, loaded_dimensions):
    """Les 1 008 règles chargées sont identiques au CSV (règle et valeur)."""
    csv_rows = read_csv("account_dimension_rules.csv")
    assert len(csv_rows) == 1008
    loaded = {}
    for r in db_session.scalars(select(AccountDimensionRule)):
        loaded[(r.main_account.account_number, r.dimension.code)] = (
            r.rule, r.value.value if r.value else "")
    assert len(loaded) == 1008
    for row in csv_rows:
        key = (row["account_number"], row["dimension"])
        assert loaded[key] == (row["rule"], row["value"] or ""), key


# --- Critère 9 : service de consultation pour T-007 ----------------------------------

def test_c09_get_account_rules_returns_six(db_session, loaded_dimensions):
    rules = get_account_rules(db_session, "PCG-CABINET", "706100")
    assert len(rules) == 6
    assert list(rules) == [r["code"] for r in sorted(
        read_csv("dimensions.csv"), key=lambda r: int(r["order"]))]
    assert set(rules) == set(DIMS)
    assert rules["NatureReporting"].rule == "DERIVED"
    assert rules["NatureReporting"].value.value == "CA01"


def test_c09_get_account_rules_unknown(db_session, loaded_dimensions):
    with pytest.raises(BusinessRuleViolation) as e:
        get_account_rules(db_session, "PCG-CABINET", "999999")
    assert e.value.code == "REF-UNKNOWN"
    with pytest.raises(BusinessRuleViolation) as e:
        get_account_rules(db_session, "NOPE", "706100")
    assert e.value.code == "REF-UNKNOWN"


# --- Critère 7 : CSV modifiés -----------------------------------------------------------

def _rule(rows, number, dim):
    return next(r for r in rows if r["account_number"] == number and r["dimension"] == dim)


def _set(number, dim, rule, value=""):
    def edit(rows):
        r = _rule(rows, number, dim)
        r["rule"], r["value"] = rule, value
    return "account_dimension_rules.csv", edit


def _remove(number, dim):
    def edit(rows):
        rows.remove(_rule(rows, number, dim))
    return "account_dimension_rules.csv", edit


def _type_mission(value, **changes):
    def edit(rows):
        next(r for r in rows if r["value"] == value).update(changes)
    return "dim_type_mission.csv", edit


def _add_interco():
    def edit(rows):
        rows.append({"value": "ZZ99", "name": "Inconnue", "is_default": "False"})
    return "dim_interco.csv", edit


def _unknown_entity_auth():
    def edit(rows):
        rows.append({"dimension": "Agence", "value": "PAR", "legal_entity": "XX99"})
    return "dimension_value_entities.csv", edit


CASES = {
    "derived_wrong_nature": (_set("706100", "NatureReporting", "DERIVED", "FI17"),
                             "REF-INVALID", "value"),
    "nature_optional_on_706100": (_set("706100", "NatureReporting", "OPTIONAL"),
                                  "REF-INVALID", "rule"),
    "nature_forbidden_on_account_with_nature": (_set("706100", "NatureReporting", "FORBIDDEN"),
                                                "REF-INVALID", "rule"),
    "nature_derived_on_account_without_nature": (
        _set("512100", "NatureReporting", "DERIVED", "CA01"), "REF-INVALID", "rule"),
    "nature_optional_on_account_without_nature": (
        _set("512100", "NatureReporting", "OPTIONAL"), "REF-INVALID", "rule"),
    "derived_on_other_dimension": (_set("706100", "Agence", "DERIVED", "PAR"),
                                   "REF-INVALID", "rule"),
    "dftm_on_other_dimension": (_set("706100", "NatureFlux", "DERIVED_FROM_TYPE_MISSION"),
                                "REF-INVALID", "rule"),
    "dftm_with_type_mission_forbidden": (
        _set("512100", "LigneService", "DERIVED_FROM_TYPE_MISSION"), "REF-INVALID", "rule"),
    "dftm_with_type_mission_optional": (
        _set("606100", "LigneService", "DERIVED_FROM_TYPE_MISSION"), "REF-INVALID", "rule"),
    "missing_rule": (_remove("512100", "Interco"), "REF-INVALID", "rule"),
    "fixed_value_absent": (_set("708800", "LigneService", "FIXED", "ZZ"), "REF-UNKNOWN", "value"),
    "fixed_value_wrong_dimension": (_set("708800", "LigneService", "FIXED", "PAR"),
                                    "REF-UNKNOWN", "value"),
    "fixed_without_value": (_set("708800", "LigneService", "FIXED"), "REF-UNKNOWN", "value"),
    "value_on_optional_rule": (_set("606100", "LigneService", "OPTIONAL", "CO"),
                               "REF-INVALID", "value"),
    "unknown_rule": (_set("606100", "LigneService", "MAYBE"), "REF-INVALID", "rule"),
    "type_mission_wrong_prefix": (_type_mission("CO_TEN", derived_service_line="SO"),
                                  "REF-INVALID", "derived_value"),
    "type_mission_unknown_line": (_type_mission("CO_TEN", derived_service_line="XX"),
                                  "REF-UNKNOWN", "derived_value"),
    "type_mission_no_line": (_type_mission("CO_TEN", derived_service_line=""),
                             "REF-INVALID", "derived_value"),
    "interco_unknown_entity": (_add_interco(), "REF-UNKNOWN", "value"),
    "authorization_unknown_entity": (_unknown_entity_auth(), "REF-UNKNOWN", "legal_entity"),
}


@pytest.mark.parametrize("name", sorted(CASES))
def test_c07_modified_csv_rejected_nothing_written(
    db_session, five_entities, loaded_chart, tmp_path, name
):
    (fname, edit), code, field = CASES[name]
    ref = copy_ref(tmp_path)
    edit_csv(ref / fname, edit)
    with pytest.raises((BusinessRuleViolation, BusinessRuleViolations)) as exc:
        load_financial_dimensions(db_session, "PCG-CABINET", ref)
    e = exc.value
    errs = e.violations if hasattr(e, "violations") else [e]
    assert (code, field) in {(x.code, x.field) for x in errs}, [(x.code, x.field, x.message)
                                                                for x in errs]
    n = db_session.execute(text(
        "select (select count(*) from financial_dimension) + (select count(*) from dimension_value)"
        " + (select count(*) from dimension_value_legal_entity)"
        " + (select count(*) from account_dimension_rule)")).scalar()
    assert n == 0


def test_c07_errors_are_accumulated(db_session, five_entities, loaded_chart, tmp_path):
    ref = copy_ref(tmp_path)
    edit_csv(ref / "account_dimension_rules.csv", lambda rows: (
        _set("706100", "NatureReporting", "DERIVED", "FI17")[1](rows),
        _set("708800", "LigneService", "FIXED", "ZZ")[1](rows)))
    with pytest.raises(BusinessRuleViolations) as exc:
        load_financial_dimensions(db_session, "PCG-CABINET", ref)
    assert len(exc.value.violations) >= 2


def test_c07_reload_realigns_rules(db_session, client, loaded_dimensions, tmp_path):
    """Les règles sont pilotées par le référentiel : un CSV valide modifié les réaligne."""
    ref = copy_ref(tmp_path)
    edit_csv(ref / "account_dimension_rules.csv",
             lambda rows: _set("606100", "TypeMission", "FORBIDDEN")[1](rows))
    # LigneService reste OPTIONAL : valide.
    s = load_financial_dimensions(db_session, "PCG-CABINET", ref)
    assert s["account_dimension_rules"]["updated"] == 1
    assert _rules(client, "606100")["TypeMission"] == ("FORBIDDEN", None)


# --- SQL brut : contraintes CHECK / unique ---------------------------------------------------

def _rule_id(db_session, number, dim):
    return db_session.execute(text(
        "select r.id from account_dimension_rule r join main_account a on a.id=r.main_account_id"
        " join financial_dimension d on d.id=r.dimension_id"
        " where a.account_number=:n and d.code=:d"), {"n": number, "d": dim}).scalar()


def _value_id(db_session, dim, value):
    return db_session.execute(text(
        "select v.id from dimension_value v join financial_dimension d on d.id=v.dimension_id"
        " where d.code=:d and v.value=:v"), {"d": dim, "v": value}).scalar()


@pytest.mark.parametrize("rule,with_value", [
    ("FIXED", False), ("DERIVED", False), ("REQUIRED_EXCLUDING", False),
    ("OPTIONAL", True), ("REQUIRED", True), ("FORBIDDEN", True),
    ("DERIVED_FROM_TYPE_MISSION", True), ("BIDON", False),
])
def test_check_value_id_depends_on_rule(db_session, loaded_dimensions, rule, with_value):
    rid = _rule_id(db_session, "606100", "LigneService")
    vid = _value_id(db_session, "LigneService", "CO")
    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            db_session.execute(
                text("update account_dimension_rule set rule=:r, value_id=:v where id=:i"),
                {"r": rule, "v": vid if with_value else None, "i": rid})


def test_check_valid_combination_accepted(db_session, loaded_dimensions):
    rid = _rule_id(db_session, "606100", "LigneService")
    vid = _value_id(db_session, "LigneService", "CO")
    with db_session.begin_nested():
        db_session.execute(
            text("update account_dimension_rule set rule='FIXED', value_id=:v, is_editable=false where id=:i"),
            {"v": vid, "i": rid})


def test_unique_rule_per_account_and_dimension(db_session, loaded_dimensions):
    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            db_session.execute(text(
                "insert into account_dimension_rule (id, main_account_id, dimension_id, rule,"
                " created_at, updated_at) select gen_random_uuid(), main_account_id,"
                " dimension_id, 'OPTIONAL', now(), now() from account_dimension_rule limit 1"))
