"""T-013 : valeurs par défaut et caractère modifiable des règles d'axes (paramétrage, PATCH,
rechargement, désactivation). Contexte : `ledgers_ready` (référentiel complet, 5 entités)."""
import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.core.errors import BusinessRuleViolation, BusinessRuleViolations
from app.modules.ledger.services import load_financial_dimensions
from tests.ledger.conftest import assert_error
from tests.ledger.csv_helpers import copy_ref, edit_csv, read_csv

CH = "/charts-of-accounts/PCG-CABINET"
EDITABLE_RULES = {"REQUIRED", "OPTIONAL", "REQUIRED_EXCLUDING", "FORBIDDEN"}


def url(acc, dim):
    return f"{CH}/main-accounts/{acc}/dimension-rules/{dim}"


def patch(client, acc, dim, **body):
    return client.patch(url(acc, dim), json=body)


def rules(client, acc):
    r = client.get(f"{CH}/main-accounts/{acc}/dimension-rules")
    assert r.status_code == 200, r.text
    return {x["dimension"]: x for x in r.json()}


def all_rules(client):
    r = client.get(f"{CH}/dimension-rules")
    assert r.status_code == 200, r.text
    return {(x["account_number"], x["dimension"]): x for x in r.json()}


def test_c01_initial_state_all_1008_rules(client, ledgers_ready, db_session):
    csv_rules = {(r["account_number"], r["dimension"]): r["rule"]
                 for r in read_csv("account_dimension_rules.csv")}
    got = all_rules(client)
    assert len(got) == len(csv_rules) == 1008
    for key, rule in csv_rules.items():
        x = got[key]
        assert x["rule"] == rule
        assert x["default_value"] is None, key
        assert x["is_editable"] is (rule in EDITABLE_RULES), (key, rule)
    # un rechargement ne change rien
    load_financial_dimensions(db_session, "PCG-CABINET", copy_ref_root())
    db_session.flush()
    assert all_rules(client) == got


def copy_ref_root():
    from tests.ledger.csv_helpers import REF
    return REF


def test_c01_patch_response_and_get_expose_fields(client, ledgers_ready):
    r = patch(client, "616000", "Agence", default_value="SIEGE")
    assert r.status_code == 200, r.text
    assert r.json() == {"chart_of_accounts": "PCG-CABINET", "account_number": "616000",
                        "dimension": "Agence", "rule": "REQUIRED", "value": None,
                        "default_value": "SIEGE", "is_editable": True}
    assert rules(client, "616000")["Agence"] == r.json()
    # absent = inchangé ; code insensible à la casse
    r = patch(client, "616000", "Agence", is_editable=False)
    assert r.json()["default_value"] == "SIEGE" and r.json()["is_editable"] is False
    r = patch(client, "616000", "Agence", default_value=None)
    assert r.json()["default_value"] is None and r.json()["is_editable"] is False
    r = patch(client, "616000", "Agence", default_value="siege")
    assert r.json()["default_value"] == "SIEGE"


def test_c03_nature_editable_flag_patch(client, ledgers_ready):
    r = patch(client, "706100", "NatureReporting", is_editable=True)
    assert r.status_code == 200 and r.json()["is_editable"] is True
    assert r.json()["rule"] == "DERIVED" and r.json()["value"] == "CA01"


@pytest.mark.parametrize("acc,dim,body", [
    ("512100", "Interco", {"default_value": "BE01"}),            # FORBIDDEN
    ("708800", "LigneService", {"default_value": "AT"}),         # FIXED
    ("706100", "NatureReporting", {"default_value": "CA01"}),    # DERIVED
    ("706100", "LigneService", {"default_value": "CO"}),         # DERIVED_FROM_TYPE_MISSION
])
def test_c08_default_forbidden_by_rule(client, ledgers_ready, acc, dim, body):
    assert_error(patch(client, acc, dim, **body), 422, "REF-INVALID", "default_value")
    assert rules(client, acc)[dim]["default_value"] is None


@pytest.mark.parametrize("acc,dim", [("708800", "LigneService"), ("706100", "LigneService")])
def test_c08_editable_true_refused_fixed_and_dftm(client, ledgers_ready, acc, dim):
    assert_error(patch(client, acc, dim, is_editable=True), 422, "REF-INVALID", "is_editable")
    assert rules(client, acc)[dim]["is_editable"] is False
    assert patch(client, acc, dim, is_editable=False).status_code == 200


def test_c08_default_other_dimension_unknown(client, ledgers_ready):
    assert_error(patch(client, "606100", "TypeMission", default_value="PAR"), 422,
                 "REF-UNKNOWN", "default_value")
    assert_error(patch(client, "606100", "TypeMission", default_value="ZZZ_XX"), 422,
                 "REF-UNKNOWN", "default_value")


def test_c08_default_inactive_refused(client, ledgers_ready):
    assert client.patch("/financial-dimensions/Agence/values/LYO",
                        json={"is_active": False}).status_code == 200
    assert_error(patch(client, "616000", "Agence", default_value="LYO"), 422,
                 "REF-INVALID", "default_value")


def test_c08_default_header_refused(client, ledgers_ready, db_session):
    # NatureReporting n'admet pas de défaut (DERIVED) : on utilise une dimension à règle O/F.
    db_session.execute(text(
        "update dimension_value set is_header = true where value = 'LYO' and dimension_id ="
        " (select id from financial_dimension where code = 'Agence')"))
    db_session.flush()
    assert_error(patch(client, "616000", "Agence", default_value="LYO"), 422,
                 "REF-INVALID", "default_value")


def test_c08_rule_field_refused(client, ledgers_ready):
    assert_error(patch(client, "616000", "Agence", rule="FORBIDDEN"), 422, "REF-INVALID", "rule")
    assert rules(client, "616000")["Agence"]["rule"] == "REQUIRED"
    assert_error(patch(client, "616000", "Agence", value="PAR"), 422, "REF-INVALID", "value")


def test_c08_unknown_account_dimension(client, ledgers_ready):
    # Plan, compte, dimension adressés par l'URL : 404 (ADR-001)
    assert_error(patch(client, "999999", "Agence", default_value="PAR"), 404, "REF-NOT-FOUND",
                 "account_number")
    assert_error(patch(client, "616000", "Zzz", default_value="PAR"), 404, "REF-NOT-FOUND",
                 "dimension")
    r = client.patch("/charts-of-accounts/NOPE/main-accounts/616000/dimension-rules/Agence",
                     json={"is_editable": True})
    assert_error(r, 404, "REF-NOT-FOUND", "chart_of_accounts")


def test_get_single_rule_and_404(client, ledgers_ready):
    r = client.get(url("616000", "Agence"))
    assert r.status_code == 200 and r.json()["dimension"] == "Agence"
    assert_error(client.get(url("999999", "Agence")), 404, "REF-NOT-FOUND", "account_number")
    assert_error(client.get(url("616000", "Zzz")), 404, "REF-NOT-FOUND", "dimension")
    assert_error(client.get(f"{CH}/main-accounts/999999/dimension-rules"), 404, "REF-NOT-FOUND")


def test_r6_editable_on_forbidden_rule_refused(client, ledgers_ready):
    assert rules(client, "616000")["NatureFlux"]["rule"] == "FORBIDDEN"
    assert_error(patch(client, "616000", "NatureFlux", is_editable=True), 422, "REF-INVALID",
                 "is_editable")
    assert patch(client, "616000", "NatureFlux", is_editable=False).status_code == 200


def test_r6_empty_patch_refused(client, ledgers_ready):
    assert_error(patch(client, "616000", "Agence"), 422, "REF-INVALID")


def test_c08_violations_grouped_and_atomic(client, ledgers_ready):
    # 708800 / LigneService (FIXED) : défaut + is_editable + champ rule → trois violations
    r = patch(client, "708800", "LigneService", default_value="AT", is_editable=True, rule="O")
    assert r.status_code == 422
    fields = sorted(e["field"] for e in r.json()["errors"])
    assert fields == ["default_value", "is_editable", "rule"], r.text
    # une violation + une modification valide : rien n'est appliqué
    r = patch(client, "616000", "Agence", default_value="SIEGE", rule="X")
    assert r.status_code == 422
    assert rules(client, "616000")["Agence"]["default_value"] is None


def test_c08_required_excluding_default_equal_excluded(client, ledgers_ready, db_session):
    db_session.execute(text(
        "update account_dimension_rule set rule='REQUIRED_EXCLUDING', value_id=(select v.id from"
        " dimension_value v join financial_dimension d on d.id=v.dimension_id where d.code='Agence'"
        " and v.value='SIEGE') where main_account_id=(select id from main_account where"
        " account_number='641100') and dimension_id=(select id from financial_dimension"
        " where code='Agence')"))
    db_session.flush()
    assert_error(patch(client, "641100", "Agence", default_value="SIEGE"), 422,
                 "REF-INVALID", "default_value")
    assert patch(client, "641100", "Agence", default_value="PAR").status_code == 200


# --- Critère 9 : rechargement ---------------------------------------------------------------

def _reload(db_session, ref):
    s = load_financial_dimensions(db_session, "PCG-CABINET", ref)
    db_session.flush()
    return s


def test_c09_reload_keeps_defaults_and_editable(client, ledgers_ready, db_session):
    assert patch(client, "706100", "NatureReporting", is_editable=True).status_code == 200
    assert patch(client, "616000", "Agence", default_value="SIEGE").status_code == 200
    assert patch(client, "606100", "TypeMission", default_value="ST_STR").status_code == 200
    assert patch(client, "708800", "Interco", default_value="BE01", is_editable=False
                 ).status_code == 200
    before = all_rules(client)
    _reload(db_session, copy_ref_root())
    assert all_rules(client) == before
    assert before[("616000", "Agence")]["default_value"] == "SIEGE"
    assert before[("708800", "Interco")]["is_editable"] is False


def test_c09_reload_incompatible_forbidden_with_default(client, ledgers_ready, db_session, tmp_path):
    assert patch(client, "616000", "Agence", default_value="SIEGE").status_code == 200
    ref = copy_ref(tmp_path)

    def edit(rows):
        for r in rows:
            if (r["account_number"], r["dimension"]) == ("616000", "Agence"):
                r["rule"], r["value"] = "FORBIDDEN", ""
    edit_csv(ref / "account_dimension_rules.csv", edit)
    before = all_rules(client)
    with pytest.raises((BusinessRuleViolation, BusinessRuleViolations)) as exc:
        load_financial_dimensions(db_session, "PCG-CABINET", ref)
    e = exc.value
    errs = e.violations if hasattr(e, "violations") else [e]
    assert any(x.code == "REF-INVALID" and "[compte 616000 / Agence]" in x.message for x in errs), \
        [(x.code, x.message) for x in errs]
    assert all_rules(client) == before


def test_c09_reload_compatible_family_change_keeps_setting(client, ledgers_ready, db_session, tmp_path):
    assert patch(client, "616000", "Agence", default_value="SIEGE").status_code == 200
    ref = copy_ref(tmp_path)

    def edit(rows):
        for r in rows:
            if (r["account_number"], r["dimension"]) == ("616000", "Agence"):
                r["rule"] = "OPTIONAL"
    edit_csv(ref / "account_dimension_rules.csv", edit)
    _reload(db_session, ref)
    x = rules(client, "616000")["Agence"]
    assert (x["rule"], x["default_value"], x["is_editable"]) == ("OPTIONAL", "SIEGE", True)


def test_c09_reload_to_fixed_resets_editable(client, ledgers_ready, db_session, tmp_path):
    assert rules(client, "606100")["LigneService"]["is_editable"] is True
    ref = copy_ref(tmp_path)

    def edit(rows):
        for r in rows:
            if (r["account_number"], r["dimension"]) == ("606100", "LigneService"):
                r["rule"], r["value"] = "FIXED", "ST"
    edit_csv(ref / "account_dimension_rules.csv", edit)
    _reload(db_session, ref)
    x = rules(client, "606100")["LigneService"]
    assert (x["rule"], x["is_editable"], x["default_value"]) == ("FIXED", False, None)


def test_c09_reload_default_equals_new_excluded_value(client, ledgers_ready, db_session, tmp_path):
    assert patch(client, "616000", "Agence", default_value="SIEGE").status_code == 200
    ref = copy_ref(tmp_path)

    def edit(rows):
        for r in rows:
            if (r["account_number"], r["dimension"]) == ("616000", "Agence"):
                r["rule"], r["value"] = "REQUIRED_EXCLUDING", "SIEGE"
    edit_csv(ref / "account_dimension_rules.csv", edit)
    with pytest.raises((BusinessRuleViolation, BusinessRuleViolations)) as exc:
        load_financial_dimensions(db_session, "PCG-CABINET", ref)
    e = exc.value
    errs = e.violations if hasattr(e, "violations") else [e]
    assert any("[compte 616000 / Agence]" in x.message for x in errs)


def test_c09_reload_derived_editable_kept(client, ledgers_ready, db_session):
    patch(client, "706100", "NatureReporting", is_editable=True)
    _reload(db_session, copy_ref_root())
    assert rules(client, "706100")["NatureReporting"]["is_editable"] is True


# --- Critère 10 : désactivation -------------------------------------------------------------

def test_c10_default_value_cannot_be_deactivated(client, ledgers_ready):
    assert patch(client, "616000", "Agence", default_value="SIEGE").status_code == 200
    r = client.patch("/financial-dimensions/Agence/values/SIEGE", json={"is_active": False})
    assert_error(r, 422, "REF-INVALID")
    assert "par défaut" in r.text
    assert patch(client, "616000", "Agence", default_value=None).status_code == 200
    r = client.patch("/financial-dimensions/Agence/values/SIEGE", json={"is_active": False})
    assert r.status_code == 200, r.text
    assert r.json()["is_active"] is False


def test_c10_default_of_inactive_account_does_not_block(client, ledgers_ready):
    assert patch(client, "616000", "Agence", default_value="LYO").status_code == 200
    assert client.patch(f"{CH}/main-accounts/616000", json={"is_active": False}).status_code == 200
    r = client.patch("/financial-dimensions/Agence/values/LYO", json={"is_active": False})
    assert r.status_code == 200, r.text


# --- Critère 11 : CHECK en base contournées en SQL brut ----------------------------------------

def _rid(s, number, dim):
    return s.execute(text(
        "select r.id from account_dimension_rule r join main_account a on a.id=r.main_account_id"
        " join financial_dimension d on d.id=r.dimension_id where a.account_number=:n and d.code=:d"),
        {"n": number, "d": dim}).scalar()


def _vid(s, dim, value):
    return s.execute(text(
        "select v.id from dimension_value v join financial_dimension d on d.id=v.dimension_id"
        " where d.code=:d and v.value=:v"), {"d": dim, "v": value}).scalar()


@pytest.mark.parametrize("acc,dim,dval", [
    ("708800", "LigneService", "AT"),        # FIXED
    ("706100", "NatureReporting", "CA01"),   # DERIVED
    ("512100", "Interco", "BE01"),           # FORBIDDEN
    ("706100", "LigneService", "CO"),        # DERIVED_FROM_TYPE_MISSION
])
def test_c11_check_default_by_rule(db_session, ledgers_ready, acc, dim, dval):
    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            db_session.execute(
                text("update account_dimension_rule set default_value_id=:v where id=:i"),
                {"v": _vid(db_session, dim, dval), "i": _rid(db_session, acc, dim)})


def test_c11_check_editable_by_rule(db_session, ledgers_ready):
    for acc, dim in (("706100", "LigneService"), ("708800", "LigneService")):
        with pytest.raises(IntegrityError):
            with db_session.begin_nested():
                db_session.execute(
                    text("update account_dimension_rule set is_editable=true where id=:i"),
                    {"i": _rid(db_session, acc, dim)})


def test_c11_check_default_not_excluded(db_session, ledgers_ready):
    siege = _vid(db_session, "Agence", "SIEGE")
    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            db_session.execute(
                text("update account_dimension_rule set rule='REQUIRED_EXCLUDING', value_id=:v,"
                     " default_value_id=:v where id=:i"),
                {"v": siege, "i": _rid(db_session, "641100", "Agence")})


def test_c11_check_valid_default_accepted_in_sql(db_session, ledgers_ready):
    with db_session.begin_nested():
        db_session.execute(
            text("update account_dimension_rule set default_value_id=:v where id=:i"),
            {"v": _vid(db_session, "Agence", "SIEGE"), "i": _rid(db_session, "616000", "Agence")})


def test_c11_is_editable_not_null(db_session, ledgers_ready):
    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            db_session.execute(
                text("update account_dimension_rule set is_editable=NULL where id=:i"),
                {"i": _rid(db_session, "616000", "Agence")})
