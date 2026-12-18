"""T-013 : moteur de combinaisons avec valeurs par défaut et modifiabilité par compte
(ADR-004 décisions 3 et 4). Contexte : `ledgers_ready`."""
import pytest
from sqlalchemy import text

from tests.ledger.test_combinations_rules import PAR_TM, ko, ok, run, src
from tests.ledger.test_rule_defaults import patch, rules

ACC = "616000"  # Agence REQUIRED ; NatureReporting DERIVED FI17 ; TM/LS OPTIONAL ; Interco REQUIRED


def setp(client, acc, dim, **body):
    r = patch(client, acc, dim, **body)
    assert r.status_code == 200, r.text
    return r


# --- Critère 2 : nature automatique -----------------------------------------------------------

def test_c02_nature_automatic_and_rg14(db_session, ledgers_ready):
    res = ok(db_session, "FR01", "706100", PAR_TM)
    assert src(res)["NatureReporting"] == ("CA01", "DERIVED")
    assert ko(db_session, "FR01", "706100", {**PAR_TM, "NatureReporting": "CA23"}) == [
        ("RG-14", "NatureReporting")]


# --- Critère 3 : nature modifiable ------------------------------------------------------------

def test_c03_nature_editable(db_session, client, ledgers_ready):
    setp(client, "706100", "NatureReporting", is_editable=True)
    res = ok(db_session, "FR01", "706100", {**PAR_TM, "NatureReporting": "CA23"})
    assert src(res)["NatureReporting"] == ("CA23", "ENTERED")
    assert "CA23" in res.display_value
    res = ok(db_session, "FR01", "706100", PAR_TM)
    assert src(res)["NatureReporting"] == ("CA01", "DERIVED")
    res = ok(db_session, "FR01", "706100", {**PAR_TM, "NatureReporting": "CA01"})
    assert src(res)["NatureReporting"] == ("CA01", "ENTERED")
    assert ko(db_session, "FR01", "706100", {**PAR_TM, "NatureReporting": "CA00"}) == [
        ("RG-16", "NatureReporting")]


def test_c03_nature_editable_inactive_nature_rg16(db_session, client, ledgers_ready):
    setp(client, "706100", "NatureReporting", is_editable=True)
    db_session.execute(text(
        "update dimension_value set is_active = false where value = 'CA23' and dimension_id ="
        " (select id from financial_dimension where code = 'NatureReporting')"))
    db_session.flush()
    assert ko(db_session, "FR01", "706100", {**PAR_TM, "NatureReporting": "CA23"}) == [
        ("RG-16", "NatureReporting")]


def test_c03_nature_editable_then_back_to_imposed(db_session, client, ledgers_ready):
    setp(client, "706100", "NatureReporting", is_editable=True)
    setp(client, "706100", "NatureReporting", is_editable=False)
    assert ko(db_session, "FR01", "706100", {**PAR_TM, "NatureReporting": "CA23"}) == [
        ("RG-14", "NatureReporting")]


def test_c03_nature_editable_only_on_that_account(db_session, client, ledgers_ready):
    setp(client, "706100", "NatureReporting", is_editable=True)
    # 606100 : nature FI11 toujours imposée
    assert ko(db_session, "FR01", ACC, {"Agence": "PAR", "NatureReporting": "FI11"}) == [
        ("RG-14", "NatureReporting")]


# --- Critères 4 et 5 : défaut Agence ---------------------------------------------------------

def test_c04_default_editable(db_session, client, ledgers_ready):
    setp(client, ACC, "Agence", default_value="SIEGE")
    assert src(ok(db_session, "FR01", ACC, {}))["Agence"] == ("SIEGE", "DEFAULT")
    assert src(ok(db_session, "FR01", ACC, {"Agence": "PAR"}))["Agence"] == ("PAR", "ENTERED")
    # BE01 : SIEGE non autorisé, défaut ignoré -> RG-11 (pas RG-13)
    assert ko(db_session, "BE01", ACC, {}) == [("RG-11", "Agence")]
    assert src(ok(db_session, "BE01", ACC, {"Agence": "BRU"}))["Agence"] == ("BRU", "ENTERED")


def test_c05_default_imposed(db_session, client, ledgers_ready):
    setp(client, ACC, "Agence", default_value="SIEGE", is_editable=False)
    assert ko(db_session, "FR01", ACC, {"Agence": "PAR"}) == [("RG-11", "Agence")]
    assert src(ok(db_session, "FR01", ACC, {}))["Agence"] == ("SIEGE", "DEFAULT")


def test_c04_default_persisted_in_combination(db_session, client, ledgers_ready):
    setp(client, ACC, "Agence", default_value="SIEGE")
    res = ok(db_session, "FR01", ACC, {}, persist=True)
    assert res.display_value.startswith(f"{ACC}-SIEGE-")
    res2 = ok(db_session, "FR01", ACC, {"Agence": "SIEGE"}, persist=True)
    assert res2.display_value == res.display_value


# --- Critère 6 : défaut TypeMission -> LigneService --------------------------------------------

def test_c06_default_type_mission_derives_service_line(db_session, client, ledgers_ready):
    setp(client, "606100", "TypeMission", default_value="ST_STR")
    res = ok(db_session, "FR01", "606100", {"Agence": "PAR"})
    assert src(res)["TypeMission"] == ("ST_STR", "DEFAULT")
    assert src(res)["LigneService"][0] == "ST"
    res = ok(db_session, "FR01", "606100", {"Agence": "PAR", "TypeMission": "CO_TEN"})
    assert src(res)["TypeMission"] == ("CO_TEN", "ENTERED")
    assert src(res)["LigneService"][0] == "CO"


def test_c06_default_tm_contradicting_service_line_rg14(db_session, client, ledgers_ready):
    setp(client, "606100", "TypeMission", default_value="ST_STR")
    errs = ko(db_session, "FR01", "606100", {"Agence": "PAR", "LigneService": "SO"})
    assert errs == [("RG-14", "LigneService")], errs
    res = ok(db_session, "FR01", "606100", {"Agence": "PAR", "LigneService": "ST"})
    assert src(res)["LigneService"][0] == "ST"


def test_c06_default_tm_on_dftm_account_contradiction(db_session, client, ledgers_ready):
    # 706100 : TypeMission REQUIRED, LigneService dérivée du type de mission par défaut
    setp(client, "706100", "TypeMission", default_value="CO_TEN")
    res = ok(db_session, "FR01", "706100", {"Agence": "PAR"})
    assert src(res)["TypeMission"] == ("CO_TEN", "DEFAULT")
    assert src(res)["LigneService"][0] == "CO"
    assert ko(db_session, "FR01", "706100", {"Agence": "PAR", "LigneService": "SO"}) == [
        ("RG-14", "LigneService")]


def test_c06_default_tm_removed_back_to_absent(db_session, client, ledgers_ready):
    setp(client, "606100", "TypeMission", default_value="ST_STR")
    setp(client, "606100", "TypeMission", default_value=None)
    res = ok(db_session, "FR01", "606100", {"Agence": "PAR"})
    assert src(res)["TypeMission"] == (None, None)


# --- Critère 7 : Interco ---------------------------------------------------------------------

def test_c07_interco_account_default_priority_then_999(db_session, client, ledgers_ready):
    setp(client, "708800", "Interco", default_value="BE01")
    res = ok(db_session, "FR01", "708800", {"Agence": "SIEGE"})
    assert src(res)["Interco"] == ("BE01", "DEFAULT")
    assert src(ok(db_session, "FR01", "708800", {"Agence": "SIEGE", "Interco": "999"}))[
        "Interco"] == ("999", "ENTERED")
    setp(client, "708800", "Interco", default_value=None)
    res = ok(db_session, "FR01", "708800", {"Agence": "SIEGE"})
    assert src(res)["Interco"] == ("999", "DEFAULT")


def test_c07_interco_default_not_allowed_for_entity_falls_back_999(db_session, client, ledgers_ready):
    # Interco FR01 interdit dans FR01 (RG-13) : défaut ignoré, 999 retenu.
    setp(client, "708800", "Interco", default_value="FR01")
    res = ok(db_session, "FR01", "708800", {"Agence": "SIEGE"})
    assert src(res)["Interco"] == ("999", "DEFAULT")
    assert src(ok(db_session, "BE01", "708800", {"Agence": "BRU"}))["Interco"] == ("FR01", "DEFAULT")
    # une saisie explicite de FR01 dans FR01 reste refusée
    assert ko(db_session, "FR01", "708800", {"Agence": "SIEGE", "Interco": "FR01"}) == [
        ("RG-13", "Interco")]


def test_c07_interco_imposed_default_rejects_other(db_session, client, ledgers_ready):
    setp(client, "708800", "Interco", default_value="BE01", is_editable=False)
    assert ko(db_session, "FR01", "708800", {"Agence": "SIEGE", "Interco": "LU01"}) == [
        ("RG-11", "Interco")]


# --- Table de vérité ADR-004 décision 3 -------------------------------------------------------
# Dimension Agence de 616000, défaut SIEGE (autorisé FR01 uniquement).
# état : ALLOWED (FR01, actif), NOT_ALLOWED (BE01), INACTIVE (FR01, SIEGE désactivée)
# saisie : ABSENT, EQUAL (SIEGE), DIFF (autre agence de l'entité)
OK = "ok"
TT = [
    # (état, editable, saisie, attendu)
    ("ALLOWED", True, "ABSENT", ("SIEGE", "DEFAULT")),
    ("ALLOWED", True, "EQUAL", ("SIEGE", "ENTERED")),
    ("ALLOWED", True, "DIFF", ("PAR", "ENTERED")),
    ("ALLOWED", False, "ABSENT", ("SIEGE", "DEFAULT")),
    ("ALLOWED", False, "EQUAL", ("SIEGE", "ENTERED")),
    ("ALLOWED", False, "DIFF", [("RG-11", "Agence")]),
    ("NOT_ALLOWED", True, "ABSENT", [("RG-11", "Agence")]),
    ("NOT_ALLOWED", True, "EQUAL", [("RG-13", "Agence")]),
    ("NOT_ALLOWED", True, "DIFF", ("BRU", "ENTERED")),
    ("NOT_ALLOWED", False, "ABSENT", [("RG-11", "Agence")]),
    ("NOT_ALLOWED", False, "EQUAL", [("RG-13", "Agence")]),
    ("NOT_ALLOWED", False, "DIFF", ("BRU", "ENTERED")),
    ("INACTIVE", True, "ABSENT", [("RG-11", "Agence")]),
    ("INACTIVE", True, "EQUAL", [("RG-16", "Agence")]),
    ("INACTIVE", True, "DIFF", ("PAR", "ENTERED")),
    ("INACTIVE", False, "ABSENT", [("RG-11", "Agence")]),
    ("INACTIVE", False, "EQUAL", [("RG-16", "Agence")]),
    ("INACTIVE", False, "DIFF", ("PAR", "ENTERED")),
]


@pytest.mark.parametrize("state,editable,entry,expected", TT,
                         ids=[f"{t[0]}-{'edit' if t[1] else 'imposed'}-{t[2]}" for t in TT])
def test_truth_table_adr004_decision3(db_session, client, ledgers_ready,
                                      state, editable, entry, expected):
    setp(client, ACC, "Agence", default_value="SIEGE", is_editable=editable)
    entity = "BE01" if state == "NOT_ALLOWED" else "FR01"
    if state == "INACTIVE":
        db_session.execute(text(
            "update dimension_value set is_active = false where value = 'SIEGE' and dimension_id ="
            " (select id from financial_dimension where code = 'Agence')"))
        db_session.flush()
    other = "BRU" if entity == "BE01" else "PAR"
    dims = {"ABSENT": {}, "EQUAL": {"Agence": "SIEGE"}, "DIFF": {"Agence": other}}[entry]
    if isinstance(expected, list):
        assert ko(db_session, entity, ACC, dims) == expected
    else:
        res = ok(db_session, entity, ACC, dims)
        assert src(res)["Agence"] == expected


# --- RG ---------------------------------------------------------------------------------------

def test_rg11_default_imposed_valid_and_violated(db_session, client, ledgers_ready):
    setp(client, ACC, "Agence", default_value="SIEGE", is_editable=False)
    ok(db_session, "FR01", ACC, {"Agence": "SIEGE"})
    assert ko(db_session, "FR01", ACC, {"Agence": "PAR"}) == [("RG-11", "Agence")]


def test_rg13_default_not_authorized_ignored(db_session, client, ledgers_ready):
    setp(client, ACC, "Agence", default_value="SIEGE")
    ok(db_session, "FR01", ACC, {})
    assert ko(db_session, "BE01", ACC, {}) == [("RG-11", "Agence")]
    assert ko(db_session, "BE01", ACC, {"Agence": "SIEGE"}) == [("RG-13", "Agence")]


def test_rg14_default_and_editable_nature(db_session, client, ledgers_ready):
    assert ko(db_session, "FR01", "706100", {**PAR_TM, "NatureReporting": "CA23"}) == [
        ("RG-14", "NatureReporting")]
    setp(client, "706100", "NatureReporting", is_editable=True)
    ok(db_session, "FR01", "706100", {**PAR_TM, "NatureReporting": "CA23"})
    # LigneService dérivée jamais modifiable
    assert ko(db_session, "FR01", "706100", {**PAR_TM, "LigneService": "SO"}) == [
        ("RG-14", "LigneService")]


def test_rg16_default_inactive_ignored_not_error(db_session, client, ledgers_ready):
    setp(client, ACC, "Agence", default_value="LYO")
    db_session.execute(text(
        "update dimension_value set is_active = false where value = 'LYO' and dimension_id ="
        " (select id from financial_dimension where code = 'Agence')"))
    db_session.flush()
    assert ko(db_session, "FR01", ACC, {}) == [("RG-11", "Agence")]


def test_rg15_dimension_default_still_applies_without_account_default(db_session, ledgers_ready):
    assert src(ok(db_session, "FR01", ACC, {"Agence": "PAR"}))["Interco"] == ("999", "DEFAULT")


# --- Critère 11 : combinaisons existantes -----------------------------------------------------

def test_c11_combination_created_before_default_still_reusable(db_session, client, ledgers_ready):
    first = ok(db_session, "FR01", ACC, {"Agence": "SIEGE"}, persist=True)
    setp(client, ACC, "Agence", default_value="SIEGE", is_editable=False)
    again = ok(db_session, "FR01", ACC, {"Agence": "SIEGE"}, persist=True)
    assert again.display_value == first.display_value
    r = client.get(f"/charts-of-accounts/PCG-CABINET/dimension-combinations/{first.display_value}")
    assert r.status_code == 200 and r.json()["account"] == ACC
    # combinaison à agence PAR créée avant l'imposition du défaut : toujours relue
    setp(client, ACC, "Agence", default_value=None, is_editable=True)
    old = ok(db_session, "FR01", ACC, {"Agence": "PAR"}, persist=True)
    setp(client, ACC, "Agence", default_value="SIEGE", is_editable=False)
    assert client.get(
        f"/charts-of-accounts/PCG-CABINET/dimension-combinations/{old.display_value}"
    ).status_code == 200
    assert ko(db_session, "FR01", ACC, {"Agence": "PAR"}) == [("RG-11", "Agence")]


def test_c11_api_dry_run_uses_default(client, ledgers_ready):
    setp(client, ACC, "Agence", default_value="SIEGE")
    r = client.post("/legal-entities/FR01/dimension-combinations", params={"dry_run": "true"},
                    json={"account": ACC, "dimensions": {}})
    assert r.status_code == 200, r.text
    ag = {d["dimension"]: d for d in r.json()["dimensions"]}["Agence"]
    assert (ag["value"], ag["source"]) == ("SIEGE", "DEFAULT")


# --- ADR-004 décision 4 : nature modifiable limitée au regroupement -------------------------

def _nature(res):
    return src(res)["NatureReporting"]


def _nat_ko(db, acc, nature, extra=None):
    return ko(db, "FR01", acc, {"Agence": "PAR", **(extra or {}), "NatureReporting": nature})


def test_a1_expense_account_same_header_only(db_session, client, ledgers_ready):
    setp(client, "606100", "NatureReporting", is_editable=True)
    for nat in ("FI10", "FI17"):
        res = ok(db_session, "FR01", "606100", {"Agence": "PAR", "NatureReporting": nat})
        assert _nature(res) == (nat, "ENTERED")
    for nat in ("CA23", "AM01", "HE01"):
        errs = _nat_ko(db_session, "606100", nat)
        assert errs == [("RG-14", "NatureReporting")], (nat, errs)
    assert _nature(ok(db_session, "FR01", "606100", {"Agence": "PAR"})) == ("FI11", "DERIVED")


def test_a1_violation_message_cites_natures_and_group(db_session, client, ledgers_ready):
    from tests.ledger.test_combinations_rules import run  # noqa: F401
    from app.core.errors import BusinessRuleViolation
    from app.modules.ledger.dimensions import resolve_combination
    setp(client, "606100", "NatureReporting", is_editable=True)
    with pytest.raises(BusinessRuleViolation) as e:
        resolve_combination(db_session, "FR01", "606100",
                            {"Agence": "PAR", "NatureReporting": "CA23"}, persist=False)
    assert e.value.code == "RG-14" and e.value.field == "NatureReporting"
    assert "CA23" in e.value.message and "FI11" in e.value.message and "FI00" in e.value.message


def test_a1_nature_without_header_accepts_only_itself(db_session, client, ledgers_ready):
    setp(client, "625120", "NatureReporting", is_editable=True)
    assert _nature(ok(db_session, "FR01", "625120", {"Agence": "PAR", "NatureReporting": "PR09"})
                   ) == ("PR09", "ENTERED")
    assert _nat_ko(db_session, "625120", "FI17") == [("RG-14", "NatureReporting")]
    assert _nat_ko(db_session, "625120", "PR08") == [("RG-14", "NatureReporting")]


def test_a1_statistical_account_only_excluded_natures(db_session, client, ledgers_ready):
    setp(client, "860100", "NatureReporting", is_editable=True)
    res = ok(db_session, "FR01", "860100", {**PAR_TM, "NatureReporting": "HE02"})
    assert _nature(res) == ("HE02", "ENTERED")
    assert _nat_ko(db_session, "860100", "FI11", {"TypeMission": "CO_TEN"}) == [("RG-14", "NatureReporting")]


def test_a1_revenue_account_same_header(db_session, client, ledgers_ready):
    setp(client, "706100", "NatureReporting", is_editable=True)
    res = ok(db_session, "FR01", "706100", {**PAR_TM, "NatureReporting": "CA23"})
    assert _nature(res) == ("CA23", "ENTERED")
    assert ko(db_session, "FR01", "706100", {**PAR_TM, "NatureReporting": "FI17"}) == [
        ("RG-14", "NatureReporting")]


# --- R2 : défaut TypeMission dont la ligne de service n'est pas autorisée -------------------

def test_r2_default_type_mission_service_line_not_allowed_for_entity_rg13(
        db_session, client, ledgers_ready):
    """Comportement figé : le défaut TypeMission CO_TEN est utilisable (BE01 non restreint sur
    le type de mission), mais sa ligne de service dérivée CO est restreinte à FR01 : la
    résolution pour BE01 échoue en RG-13 sur LigneService (pas d'ignorance silencieuse)."""
    assert client.put("/financial-dimensions/LigneService/values/CO/legal-entities",
                      json=["FR01"]).status_code == 200
    setp(client, "606100", "TypeMission", default_value="CO_TEN")
    assert src(ok(db_session, "FR01", "606100", {"Agence": "PAR"}))["LigneService"][0] == "CO"
    assert ko(db_session, "BE01", "606100", {"Agence": "BRU"}) == [("RG-13", "LigneService")]


# --- R4 : défaut désactivé pendant que le compte est inactif --------------------------------

def test_r4_default_deactivated_while_account_inactive_then_reactivated(
        db_session, client, ledgers_ready):
    ch = "/charts-of-accounts/PCG-CABINET/main-accounts/616000"
    setp(client, ACC, "Agence", default_value="LYO")
    assert client.patch(ch, json={"is_active": False}).status_code == 200
    assert client.patch("/financial-dimensions/Agence/values/LYO",
                        json={"is_active": False}).status_code == 200
    assert client.patch(ch, json={"is_active": True}).status_code == 200
    # défaut inactif ignoré sans erreur : Agence obligatoire -> RG-11 seule, saisie acceptée
    assert ko(db_session, "FR01", ACC, {}) == [("RG-11", "Agence")]
    assert src(ok(db_session, "FR01", ACC, {"Agence": "PAR"}))["Agence"] == ("PAR", "ENTERED")


def test_invariant_every_derived_nature_rule_has_an_account_nature(db_session, ledgers_ready):
    """Contre-revue T-013 (réserve 2) : toute règle NatureReporting DERIVED porte sur un
    compte qui a une nature, et sa valeur est cette nature."""
    from sqlalchemy import select

    from app.modules.ledger.models import AccountDimensionRule, FinancialDimension

    rules = db_session.scalars(
        select(AccountDimensionRule)
        .join(FinancialDimension, AccountDimensionRule.dimension_id == FinancialDimension.id)
        .where(FinancialDimension.code == "NatureReporting", AccountDimensionRule.rule == "DERIVED")
    ).all()
    assert len(rules) == 98
    for r in rules:
        assert r.main_account.reporting_nature is not None, r.main_account.account_number
        assert r.value.value == r.main_account.reporting_nature.code, r.main_account.account_number
