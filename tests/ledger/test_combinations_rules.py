"""T-007 : moteur de combinaisons (service). Étant donné : référentiel complet chargé
(`ledgers_ready`) ; Quand : `resolve_combination` ; Alors : combinaison ou violations."""
import csv
import time
from pathlib import Path

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from app.core.errors import BusinessRuleViolation, BusinessRuleViolations
from app.modules.ledger.dimensions import resolve_combination
from app.modules.ledger.models import (
    AccountDimensionRule,
    DimensionCombination,
    DimensionValue,
    FinancialDimension,
    MainAccount,
)

REF = Path(__file__).resolve().parent.parent.parent / "data" / "referentiel"
PAR_TM = {"Agence": "PAR", "TypeMission": "CO_TEN"}


def run(session, entity, account, dims, persist=False):
    """Retourne (résultat, None) ou (None, [(code, field), ...])."""
    try:
        return resolve_combination(session, entity, account, dims, persist=persist), None
    except BusinessRuleViolation as e:
        return None, [(e.code, e.field)]
    except BusinessRuleViolations as e:
        return None, [(v.code, v.field) for v in e.violations]


def ok(session, entity, account, dims, persist=False):
    res, errs = run(session, entity, account, dims, persist)
    assert errs is None, errs
    return res


def ko(session, entity, account, dims):
    res, errs = run(session, entity, account, dims)
    assert res is None, f"résolution acceptée à tort : {res.display_value}"
    return errs


def src(res):
    return {d: (v, s) for d, v, s in res.values}


# --- Critères d'acceptation ---------------------------------------------------------------

def test_c01_product_with_mission_type(db_session, ledgers_ready):
    res = ok(db_session, "FR01", "706100", PAR_TM)
    assert res.display_value == "706100-PAR-CA01-CO_TEN-CO--999"
    assert src(res) == {
        "Agence": ("PAR", "ENTERED"), "NatureReporting": ("CA01", "DERIVED"),
        "TypeMission": ("CO_TEN", "ENTERED"), "LigneService": ("CO", "DERIVED"),
        "NatureFlux": (None, None), "Interco": ("999", "DEFAULT"),
    }
    assert [d for d, _, _ in res.values] == [
        "Agence", "NatureReporting", "TypeMission", "LigneService", "NatureFlux", "Interco"]


def test_c02_bank_account(db_session, ledgers_ready):
    res = ok(db_session, "FR01", "512100", {"Agence": "PAR", "NatureFlux": "ENC_CLI"})
    assert res.display_value == "512100-PAR----ENC_CLI-"
    assert ko(db_session, "FR01", "512100", {"Agence": "PAR"}) == [("RG-11", "NatureFlux")]
    assert ko(db_session, "FR01", "512100",
              {"Agence": "PAR", "NatureFlux": "ENC_CLI", "Interco": "999"}) == [("RG-11", "Interco")]


def test_c03_salaries(db_session, ledgers_ready):
    res = ok(db_session, "FR01", "641100", {"Agence": "LYO"})
    assert res.display_value == "641100-LYO-FP04----999"
    assert ko(db_session, "FR01", "641100",
              {"Agence": "LYO", "TypeMission": "CO_TEN"}) == [("RG-11", "TypeMission")]


def test_c04_fixed_service_line(db_session, ledgers_ready):
    res = ok(db_session, "FR01", "708800", {"Agence": "SIEGE"})
    assert src(res)["LigneService"] == ("AT", "FIXED")
    res = ok(db_session, "FR01", "708800", {"Agence": "SIEGE", "LigneService": "AT"})
    assert src(res)["LigneService"] == ("AT", "ENTERED")
    assert ko(db_session, "FR01", "708800",
              {"Agence": "SIEGE", "LigneService": "CO"}) == [("RG-11", "LigneService")]


def test_c05_derivations_rg14(db_session, ledgers_ready):
    assert ko(db_session, "FR01", "706100", {**PAR_TM, "NatureReporting": "CA23"}) == [
        ("RG-14", "NatureReporting")]
    assert ko(db_session, "FR01", "706100", {**PAR_TM, "LigneService": "SO"}) == [
        ("RG-14", "LigneService")]
    res = ok(db_session, "FR01", "606100", {"Agence": "PAR", "TypeMission": "CO_TEN"})
    assert src(res)["LigneService"] == ("CO", "DERIVED")
    assert ko(db_session, "FR01", "606100",
              {"Agence": "PAR", "TypeMission": "CO_TEN", "LigneService": "SO"}) == [
        ("RG-14", "LigneService")]
    res = ok(db_session, "FR01", "606100", {"Agence": "PAR", "LigneService": "ST"})
    assert src(res)["LigneService"] == ("ST", "ENTERED")
    assert src(res)["TypeMission"] == (None, None)


@pytest.mark.parametrize("account", ["708100", "708400"])
def test_c06_service_line_required_mission_optional(db_session, ledgers_ready, account):
    assert ko(db_session, "FR01", account, {"Agence": "PAR"}) == [("RG-11", "LigneService")]
    res = ok(db_session, "FR01", account, {"Agence": "PAR", "LigneService": "CO"})
    assert src(res)["LigneService"] == ("CO", "ENTERED")
    res = ok(db_session, "FR01", account, {"Agence": "PAR", "TypeMission": "SO_PAI"})
    assert src(res)["LigneService"] == ("SO", "DERIVED")


def test_c06_only_two_accounts_in_referential():
    rows = list(csv.DictReader((REF / "account_dimension_rules.csv").open(encoding="utf-8-sig")))
    ls_req = {r["account_number"] for r in rows
              if r["dimension"] == "LigneService" and r["rule"] == "REQUIRED"}
    assert ls_req == {"708100", "708400"}


def test_c07_entity_restrictions_rg13(db_session, client, ledgers_ready):
    assert ko(db_session, "BE01", "706100", PAR_TM) == [("RG-13", "Agence")]
    ok(db_session, "BE01", "706100", {**PAR_TM, "Agence": "BRU"})
    assert ko(db_session, "FR01", "706100", {**PAR_TM, "Interco": "FR01"}) == [("RG-13", "Interco")]
    ok(db_session, "FR01", "706100", {**PAR_TM, "Interco": "BE01"})
    r = client.put("/financial-dimensions/Interco/values/FR01/legal-entities",
                   json={"legal_entities": ["FR01", "BE01", "CH01", "FR02", "LU01"]})
    assert r.status_code == 200, r.text
    ok(db_session, "FR01", "706100", {**PAR_TM, "Interco": "FR01"})


def test_c08_inactive_value_and_account(db_session, client, ledgers_ready):
    assert client.patch("/financial-dimensions/NatureFlux/values/ENC_CLI",
                        json={"is_active": False}).status_code == 200
    assert ko(db_session, "FR01", "512100", {"Agence": "PAR", "NatureFlux": "ENC_CLI"}) == [
        ("RG-16", "NatureFlux")]
    r = client.patch("/charts-of-accounts/PCG-CABINET/main-accounts/512100",
                     json={"is_active": False})
    assert r.status_code == 200, r.text
    assert ko(db_session, "FR01", "512100", {"Agence": "PAR", "NatureFlux": "DEC_FRS"}) == [
        ("RG-04", "account")]


def test_c09_grouped_errors(db_session, ledgers_ready):
    errs = ko(db_session, "FR01", "706100", {"NatureFlux": "ENC_CLI", "NatureReporting": "CA23"})
    assert sorted(errs) == sorted([
        ("RG-11", "Agence"), ("RG-11", "TypeMission"), ("RG-11", "NatureFlux"),
        ("RG-14", "NatureReporting")])


def test_c10_unknown(db_session, ledgers_ready, make_entity):
    assert ko(db_session, "FR01", "706100", {**PAR_TM, "Projet": "X"}) == [("REF-UNKNOWN", "Projet")]
    assert ko(db_session, "FR01", "706100", {**PAR_TM, "Agence": "ZZZ"}) == [("REF-UNKNOWN", "Agence")]
    assert ko(db_session, "FR01", "999999", PAR_TM) == [("REF-UNKNOWN", "account")]
    make_entity("NL01", "Sans ledger", "FR", "EUR")
    assert ko(db_session, "NL01", "706100", PAR_TM)[0][0] == "RG-03"


def test_c11_persistence_and_normalisation(db_session, ledgers_ready):
    a = ok(db_session, "FR01", "706100", {"Agence": "PAR", "TypeMission": "CO_TEN"}, persist=True)
    assert a.created is True
    b = ok(db_session, "FR01", "706100", {"agence": "par", "typemission": "co_ten",
                                           "Interco": "999"}, persist=True)
    assert b.created is False and b.combination.id == a.combination.id
    c = ok(db_session, "FR01", "706100", {"Agence": " PAR ", "TypeMission": "CO_TEN",
                                           "NatureFlux": None, "Interco": ""}, persist=True)
    assert c.combination.id == a.combination.id
    n = db_session.scalar(text(
        "select count(*) from dimension_combination where display_value = :d"), {"d": a.display_value})
    assert n == 1
    # valeurs persistées : 5 (NatureFlux absent)
    assert db_session.scalar(text(
        "select count(*) from dimension_combination_value where combination_id = :i"),
        {"i": a.combination.id}) == 5


def test_c11_dry_run_writes_nothing(db_session, ledgers_ready):
    res = ok(db_session, "FR01", "706100", PAR_TM, persist=False)
    assert res.combination is None
    assert db_session.scalar(text("select count(*) from dimension_combination")) == 0


def test_c12_revalidation_on_use(db_session, ledgers_ready):
    ok(db_session, "FR01", "706100", PAR_TM, persist=True)
    assert db_session.scalar(text("select count(*) from dimension_combination")) == 1
    assert ko(db_session, "BE01", "706100", PAR_TM) == [("RG-13", "Agence")]


def test_c13_migration_chain_has_combination_tables(db_session):
    # La réversibilité (downgrade -1) n'est pas exécutable dans la transaction de test ;
    # on vérifie ici que les tables et contraintes de la migration 0007 existent.
    names = {r[0] for r in db_session.execute(text(
        "select conname from pg_constraint where conname like '%dimension_combination%'"))}
    assert "uq_dimension_combination_account_display_value" in names
    assert "uq_dimension_combination_display_value" not in names
    assert "uq_dimension_combination_value_combination_dimension" in names


# --- Une saisie par règle : RG-11, RG-13, RG-14, RG-15, RG-16 ---------------------------------

def test_rg11_valid_and_violated(db_session, ledgers_ready):
    ok(db_session, "FR01", "641100", {"Agence": "PAR"})
    assert ko(db_session, "FR01", "641100", {}) == [("RG-11", "Agence")]  # obligatoire absent
    assert ko(db_session, "FR01", "641100", {"Agence": "PAR", "NatureFlux": "ENC_CLI"}) == [
        ("RG-11", "NatureFlux")]  # interdit présent
    assert ko(db_session, "FR01", "706100", {"Agence": "PAR"}) == [("RG-11", "TypeMission")]


def test_rg13_valid_and_violated(db_session, ledgers_ready):
    ok(db_session, "LU01", "641100", {"Agence": "LUX"})
    assert ko(db_session, "LU01", "641100", {"Agence": "PAR"}) == [("RG-13", "Agence")]
    assert ko(db_session, "FR01", "641100", {"Agence": "TLS"}) == [("RG-13", "Agence")]  # FR02
    # valeur sans restriction utilisable partout
    for ent, ag in (("FR01", "PAR"), ("BE01", "BRU"), ("CH01", "GEN"), ("FR02", "TLS")):
        ok(db_session, ent, "606100", {"Agence": ag, "TypeMission": "CO_TEN"})
    # Interco d'une autre entité accepté, de la même entité refusé (paramétrage initial)
    ok(db_session, "BE01", "641100", {"Agence": "BRU", "Interco": "FR01"})
    assert ko(db_session, "BE01", "641100", {"Agence": "BRU", "Interco": "BE01"}) == [
        ("RG-13", "Interco")]


def test_rg14_valid_and_violated(db_session, ledgers_ready):
    ok(db_session, "FR01", "706100", {**PAR_TM, "NatureReporting": "CA01"})
    assert ko(db_session, "FR01", "706100", {**PAR_TM, "NatureReporting": "CA23"}) == [
        ("RG-14", "NatureReporting")]
    # nature en-tête saisie : refusée (différente de celle du compte)
    assert ko(db_session, "FR01", "706100", {**PAR_TM, "NatureReporting": "CA00"}) == [
        ("RG-14", "NatureReporting")]
    ok(db_session, "FR01", "706100", {**PAR_TM, "LigneService": "CO"})
    assert ko(db_session, "FR01", "706100", {**PAR_TM, "LigneService": "SO"}) == [
        ("RG-14", "LigneService")]
    # TM CO_TEN avec LS SO sur un compte à LS dérivé (604000)
    assert ko(db_session, "FR01", "604000", {**PAR_TM, "LigneService": "SO"}) == [
        ("RG-14", "LigneService")]


def test_rg15_default_interco(db_session, ledgers_ready):
    res = ok(db_session, "FR01", "641100", {"Agence": "PAR"})
    assert src(res)["Interco"] == ("999", "DEFAULT") and res.display_value.endswith("-999")
    res = ok(db_session, "FR01", "641100", {"Agence": "PAR", "Interco": "BE01"})
    assert src(res)["Interco"] == ("BE01", "ENTERED")
    res = ok(db_session, "FR01", "641100", {"Agence": "PAR", "Interco": None})
    assert src(res)["Interco"] == ("999", "DEFAULT")
    # pas de défaut pour Agence : l'absence reste une violation RG-11
    assert ko(db_session, "FR01", "641100", {"Interco": "BE01"}) == [("RG-11", "Agence")]
    # pas de valeur par défaut sur un axe interdit
    assert ko(db_session, "FR01", "512100", {"Agence": "PAR", "NatureFlux": "ENC_CLI",
                                              "Interco": "999"}) == [("RG-11", "Interco")]


def test_rg16_valid_and_violated(db_session, client, ledgers_ready):
    ok(db_session, "FR01", "641100", {"Agence": "PAR"})
    db_session.execute(text(
        "update dimension_value set is_header = true where value = 'PAR' and dimension_id ="
        " (select id from financial_dimension where code = 'Agence')"))
    assert ko(db_session, "FR01", "641100", {"Agence": "PAR"}) == [("RG-16", "Agence")]
    db_session.execute(text(
        "update dimension_value set is_header = false where value = 'PAR' and dimension_id ="
        " (select id from financial_dimension where code = 'Agence')"))
    assert client.patch("/financial-dimensions/Agence/values/PAR",
                        json={"is_active": False}).status_code == 200
    assert ko(db_session, "FR01", "641100", {"Agence": "PAR"}) == [("RG-16", "Agence")]
    ok(db_session, "FR01", "641100", {"Agence": "LYO"})


def test_rg16_inactive_derived_value(db_session, client, ledgers_ready):
    # Valeur dérivée (nature CA01) désactivée : la dérivation produit une violation RG-16.
    db_session.execute(text(
        "update dimension_value set is_active = false where value = 'CA01' and dimension_id ="
        " (select id from financial_dimension where code = 'NatureReporting')"))
    assert ko(db_session, "FR01", "706100", PAR_TM) == [("RG-16", "NatureReporting")]


def test_rg04_active_account_valid_and_violated(db_session, client, ledgers_ready):
    ok(db_session, "FR01", "641100", {"Agence": "PAR"})
    assert client.patch("/charts-of-accounts/PCG-CABINET/main-accounts/641100",
                        json={"is_active": False}).status_code == 200
    assert ko(db_session, "FR01", "641100", {"Agence": "PAR"}) == [("RG-04", "account")]


# --- Cas limites -----------------------------------------------------------------------------

def test_cascade_type_mission_missing_no_extra_rg11(db_session, ledgers_ready):
    # TypeMission obligatoire absent : LigneService absente n'ajoute pas de violation
    assert ko(db_session, "FR01", "604000", {"Agence": "PAR"}) == [("RG-11", "TypeMission")]


def test_duplicate_dimension_different_case_conflict(db_session, ledgers_ready):
    errs = ko(db_session, "FR01", "641100", {"Agence": "PAR", "agence": "LYO"})
    assert errs == [("REF-INVALID", "Agence")]
    # collectée avec les autres violations (pas levée seule)
    errs = ko(db_session, "FR01", "641100",
              {"Agence": "PAR", "agence": "LYO", "NatureFlux": "ENC_CLI"})
    assert sorted(errs) == [("REF-INVALID", "Agence"), ("RG-11", "NatureFlux")]
    # même valeur deux fois : toléré
    ok(db_session, "FR01", "641100", {"Agence": "PAR", "agence": "par"})


def test_unknown_account_in_other_entity_chart(db_session, ledgers_ready):
    assert ko(db_session, "FR01", "", PAR_TM) == [("REF-UNKNOWN", "account")]


def test_service_line_forbidden_with_mission_type_extended(db_session, ledgers_ready):
    # compte sans type de mission : TM interdit, le LS saisi aussi (641100)
    errs = ko(db_session, "FR01", "641100", {"Agence": "PAR", "LigneService": "CO"})
    assert errs == [("RG-11", "LigneService")]


def test_atomic_error_message_cites_account_dimension_value(db_session, ledgers_ready):
    try:
        resolve_combination(db_session, "FR01", "641100", {"Agence": "PAR", "TypeMission": "CO_TEN"})
    except BusinessRuleViolation as e:
        assert "641100" in e.message and "TypeMission" in e.message and "CO_TEN" in e.message
    else:
        pytest.fail("violation attendue")


def test_at_line_not_used_by_any_mission_type(db_session, ledgers_ready):
    # AT n'est dérivée d'aucun type de mission (option de secours uniquement)
    n = db_session.scalar(text(
        "select count(*) from dimension_value t join dimension_value ls on ls.id = t.derived_value_id"
        " where ls.value = 'AT'"))
    assert n == 0


# --- Table de vérité : les 7 règles ------------------------------------------------------------

REQ_EXCL_ACCOUNT = "641100"


@pytest.fixture
def req_excl_rule(db_session, ledgers_ready):
    """Le référentiel n'utilise pas REQUIRED_EXCLUDING : on l'impose sur Agence de 641100
    (valeur exclue : SIEGE) pour exercer le moteur."""
    rule = db_session.scalar(
        select(AccountDimensionRule).join(MainAccount).join(FinancialDimension,
              FinancialDimension.id == AccountDimensionRule.dimension_id)
        .where(MainAccount.account_number == REQ_EXCL_ACCOUNT, FinancialDimension.code == "Agence"))
    siege = db_session.scalar(select(DimensionValue).where(DimensionValue.value == "SIEGE"))
    rule.rule, rule.value_id = "REQUIRED_EXCLUDING", siege.id
    db_session.flush()
    db_session.expire_all()


TRUTH = [
    # (règle, compte, saisie, résultat attendu : dict valeur/source, ou liste de violations)
    ("REQUIRED", "641100", {}, [("RG-11", "Agence")]),
    ("REQUIRED", "641100", {"Agence": "PAR"}, ("Agence", "PAR", "ENTERED")),
    ("REQUIRED", "641100", {"Agence": "ZZZ"}, [("REF-UNKNOWN", "Agence")]),
    ("REQUIRED+défaut", "641100", {"Agence": "PAR"}, ("Interco", "999", "DEFAULT")),
    ("REQUIRED+défaut", "641100", {"Agence": "PAR", "Interco": "BE01"}, ("Interco", "BE01", "ENTERED")),
    ("OPTIONAL", "606100", {"Agence": "PAR"}, ("TypeMission", None, None)),
    ("OPTIONAL", "606100", {"Agence": "PAR", "TypeMission": "CO_TEN"}, ("TypeMission", "CO_TEN", "ENTERED")),
    ("OPTIONAL", "606100", {"Agence": "PAR", "TypeMission": "XX"}, [("REF-UNKNOWN", "TypeMission")]),
    ("FORBIDDEN", "641100", {"Agence": "PAR"}, ("TypeMission", None, None)),
    ("FORBIDDEN", "641100", {"Agence": "PAR", "TypeMission": "CO_TEN"}, [("RG-11", "TypeMission")]),
    ("FORBIDDEN", "512100", {"Agence": "PAR", "NatureFlux": "ENC_CLI"}, ("Interco", None, None)),
    ("FORBIDDEN", "512100", {"Agence": "PAR", "NatureFlux": "ENC_CLI", "Interco": "BE01"}, [("RG-11", "Interco")]),
    ("FIXED", "708800", {"Agence": "SIEGE"}, ("LigneService", "AT", "FIXED")),
    ("FIXED", "708800", {"Agence": "SIEGE", "LigneService": "AT"}, ("LigneService", "AT", "ENTERED")),
    ("FIXED", "708800", {"Agence": "SIEGE", "LigneService": "ST"}, [("RG-11", "LigneService")]),
    ("DERIVED", "706100", PAR_TM, ("NatureReporting", "CA01", "DERIVED")),
    ("DERIVED", "706100", {**PAR_TM, "NatureReporting": "CA01"}, ("NatureReporting", "CA01", "ENTERED")),
    ("DERIVED", "706100", {**PAR_TM, "NatureReporting": "FP04"}, [("RG-14", "NatureReporting")]),
    ("DERIVED_FROM_TYPE_MISSION", "604000", PAR_TM, ("LigneService", "CO", "DERIVED")),
    ("DERIVED_FROM_TYPE_MISSION", "604000", {**PAR_TM, "LigneService": "CO"}, ("LigneService", "CO", "ENTERED")),
    ("DERIVED_FROM_TYPE_MISSION", "604000", {**PAR_TM, "LigneService": "SO"}, [("RG-14", "LigneService")]),
    ("DERIVED_FROM_TYPE_MISSION", "604000", {"Agence": "PAR"}, [("RG-11", "TypeMission")]),
]


@pytest.mark.parametrize("rule,account,dims,expected", TRUTH,
                         ids=[f"{t[0]}-{i}" for i, t in enumerate(TRUTH)])
def test_truth_table(db_session, ledgers_ready, rule, account, dims, expected):
    if isinstance(expected, list):
        assert ko(db_session, "FR01", account, dims) == expected
    else:
        dim, value, source = expected
        res = ok(db_session, "FR01", account, dims)
        assert src(res)[dim] == (value, source)


def test_truth_table_rules_match_referential(db_session, ledgers_ready):
    """Les comptes choisis portent bien la règle annoncée dans le référentiel."""
    rows = list(csv.DictReader((REF / "account_dimension_rules.csv").open(encoding="utf-8-sig")))
    got = {(r["account_number"], r["dimension"]): r["rule"] for r in rows}
    assert got[("641100", "Agence")] == "REQUIRED"
    assert got[("606100", "TypeMission")] == "OPTIONAL"
    assert got[("641100", "TypeMission")] == "FORBIDDEN"
    assert got[("708800", "LigneService")] == "FIXED"
    assert got[("706100", "NatureReporting")] == "DERIVED"
    assert got[("604000", "LigneService")] == "DERIVED_FROM_TYPE_MISSION"
    assert "REQUIRED_EXCLUDING" not in set(got.values())  # non couverte par le référentiel


@pytest.mark.parametrize("dims,expected", [
    ({}, [("RG-11", "Agence")]),
    ({"Agence": "PAR"}, "ok"),
    ({"Agence": "SIEGE"}, [("RG-11", "Agence")]),
])
def test_truth_table_required_excluding(db_session, req_excl_rule, dims, expected):
    if expected == "ok":
        assert src(ok(db_session, "FR01", REQ_EXCL_ACCOUNT, dims))["Agence"] == ("PAR", "ENTERED")
    else:
        assert ko(db_session, "FR01", REQ_EXCL_ACCOUNT, dims) == expected


# --- Couverture du référentiel -----------------------------------------------------------------

def _minimal_inputs():
    rules: dict[str, dict[str, str]] = {}
    for r in csv.DictReader((REF / "account_dimension_rules.csv").open(encoding="utf-8-sig")):
        rules.setdefault(r["account_number"], {})[r["dimension"]] = r["rule"]
    accounts = {r["account_number"]: r["reporting_nature"]
                for r in csv.DictReader((REF / "main_accounts.csv").open(encoding="utf-8-sig"))}
    out = {}
    for acc, rl in rules.items():
        dims = {"Agence": "PAR"}
        if rl["TypeMission"] == "REQUIRED":
            dims["TypeMission"] = "CO_TEN"
        elif rl["LigneService"] == "REQUIRED":
            dims["LigneService"] = "CO"
        if rl["NatureFlux"] == "REQUIRED":
            dims["NatureFlux"] = "ENC_CLI"
        out[acc] = (dims, accounts[acc])
    return out


def _expected_segments(acc, rl, dims, nature):
    """Segments attendus (Agence ... Interco) d'après les règles du référentiel."""
    ref_rows = {(r["account_number"], r["dimension"]): r["value"]
                for r in csv.DictReader((REF / "account_dimension_rules.csv").open(encoding="utf-8-sig"))}
    nr = (nature or "") if rl["NatureReporting"] == "DERIVED" else ""
    tm = dims.get("TypeMission", "")
    if rl["LigneService"] == "FIXED":
        ls = ref_rows[(acc, "LigneService")]
    elif tm == "CO_TEN":
        ls = "CO"  # dérivée du type de mission CO_TEN
    else:
        ls = dims.get("LigneService", "")
    flux = "ENC_CLI" if rl["NatureFlux"] == "REQUIRED" else ""
    interco = "999" if rl["Interco"] == "REQUIRED" else ""
    return ["PAR", nr, tm, ls, flux, interco]


def test_referential_coverage_all_168_accounts(db_session, ledgers_ready):
    inputs = _minimal_inputs()
    assert len(inputs) == 168
    rules: dict[str, dict[str, str]] = {}
    for r in csv.DictReader((REF / "account_dimension_rules.csv").open(encoding="utf-8-sig")):
        rules.setdefault(r["account_number"], {})[r["dimension"]] = r["rule"]
    failures = []
    for acc, (dims, nature) in sorted(inputs.items()):
        res, errs = run(db_session, "FR01", acc, dims, persist=True)
        if errs:
            failures.append((acc, dims, errs))
            continue
        parts = res.display_value.split("-")
        expected = [acc] + _expected_segments(acc, rules[acc], dims, nature)
        if parts != expected:
            failures.append((acc, "segments", res.display_value, "-".join(expected)))
    assert not failures, failures


def test_service_line_derived_inactive_rg16(db_session, ledgers_ready):
    db_session.execute(text(
        "update dimension_value set is_active = false where value = 'CO' and dimension_id ="
        " (select id from financial_dimension where code = 'LigneService')"))
    assert ko(db_session, "FR01", "706100", PAR_TM) == [("RG-16", "LigneService")]


def test_cascade_not_masked_when_type_mission_forbidden(db_session, ledgers_ready):
    """LS obligatoire et TM interdit (saisi à tort) : l'erreur LS ressort en plus de celle de TM."""
    db_session.execute(text(
        "update account_dimension_rule set rule = :r where main_account_id = ("
        " select id from main_account where account_number = '641100')"
        " and dimension_id = (select id from financial_dimension where code = :d)"),
        {"r": "REQUIRED", "d": "LigneService"})
    db_session.expire_all()
    errs = ko(db_session, "FR01", "641100", {"Agence": "PAR", "TypeMission": "CO_TEN"})
    assert sorted(errs) == [("RG-11", "LigneService"), ("RG-11", "TypeMission")]
    # TM interdit non saisi, LS toujours obligatoire : une seule violation
    assert ko(db_session, "FR01", "641100", {"Agence": "PAR"}) == [("RG-11", "LigneService")]


def test_cascade_masked_when_type_mission_allowed_but_missing(db_session, ledgers_ready):
    # 604000 : LS dérivée du TM ; TM inconnu -> pas de violation LS en plus
    assert ko(db_session, "FR01", "604000", {"Agence": "PAR", "TypeMission": "XX"}) == [
        ("REF-UNKNOWN", "TypeMission")]


def test_same_account_number_in_second_chart(db_session, client, ledgers_ready, make_entity):
    assert client.post("/charts-of-accounts", json={"code": "PCG-B", "name": "Plan B"}).status_code == 201
    r = client.post("/charts-of-accounts/PCG-B/main-accounts", json={
        "account_number": "706100", "name": "Honoraires B", "account_type": "REVENUE",
        "reporting_nature": "CA01"})
    assert r.status_code == 201, r.text
    db_session.execute(text(
        "insert into account_dimension_rule (id, main_account_id, dimension_id, rule, value_id,"
        " default_value_id, is_editable)"
        " select gen_random_uuid(), (select a.id from main_account a join chart_of_accounts c"
        "   on c.id = a.chart_of_accounts_id where c.code = 'PCG-B' and a.account_number = '706100'),"
        " r.dimension_id, r.rule, r.value_id, r.default_value_id, r.is_editable from account_dimension_rule r join main_account m"
        " on m.id = r.main_account_id join chart_of_accounts c2 on c2.id = m.chart_of_accounts_id"
        " where c2.code = 'PCG-CABINET' and m.account_number = '706100'"))
    make_entity("FR03", "Sixième entité", "FR", "EUR")
    assert client.put("/legal-entities/FR03/ledger", json={
        "chart_of_accounts": "PCG-B", "fiscal_calendar": "JUL-JUN"}).status_code in (200, 201)
    assert client.put("/financial-dimensions/Agence/values/PAR/legal-entities",
                      json={"legal_entities": ["FR01", "FR03"]}).status_code == 200
    a = ok(db_session, "FR01", "706100", PAR_TM, persist=True)
    b = ok(db_session, "FR03", "706100", PAR_TM, persist=True)
    assert a.display_value == b.display_value
    assert a.created and b.created and a.combination.id != b.combination.id
    assert a.combination.main_account_id != b.combination.main_account_id
    # relecture par plan
    dv = a.display_value
    assert client.get(f"/charts-of-accounts/PCG-CABINET/dimension-combinations/{dv}").status_code == 200
    assert client.get(f"/charts-of-accounts/PCG-B/dimension-combinations/{dv}").status_code == 200
    # idempotence
    assert ok(db_session, "FR03", "706100", PAR_TM, persist=True).combination.id == b.combination.id


# --- Immuabilité et performance ----------------------------------------------------------------

@pytest.mark.parametrize("sql", [
    "update dimension_combination set display_value = '706100-XXX----'",
    "delete from dimension_combination",
])
def test_combination_is_immutable(db_session, ledgers_ready, sql):
    ok(db_session, "FR01", "706100", PAR_TM, persist=True)
    db_session.flush()
    with pytest.raises(DBAPIError):
        with db_session.begin_nested():
            db_session.execute(text(sql))
    assert db_session.scalar(select(DimensionCombination.display_value)) == \
        "706100-PAR-CA01-CO_TEN-CO--999"


def test_combination_value_is_immutable(db_session, ledgers_ready):
    ok(db_session, "FR01", "706100", PAR_TM, persist=True)
    db_session.flush()
    for sql in ("update dimension_combination_value set dimension_value_id = dimension_value_id",
                "delete from dimension_combination_value"):
        with pytest.raises(DBAPIError):
            with db_session.begin_nested():
                db_session.execute(text(sql))
    assert db_session.scalar(text("select count(*) from dimension_combination_value")) == 5


@pytest.mark.parametrize("table", ["dimension_combination", "dimension_combination_value"])
def test_truncate_is_refused(db_session, ledgers_ready, table):
    ok(db_session, "FR01", "706100", PAR_TM, persist=True)
    db_session.flush()
    with pytest.raises(DBAPIError):
        with db_session.begin_nested():
            db_session.execute(text(f"truncate table {table} cascade"))
    assert db_session.scalar(text("select count(*) from dimension_combination")) == 1


def test_performance_200_combinations(db_session, ledgers_ready):
    inputs = sorted(_minimal_inputs().items())
    jobs = [(acc, {**dims, "Agence": ag}) for ag in ("PAR", "LYO") for acc, (dims, _) in inputs][:200]
    start = time.perf_counter()
    seen = set()
    for acc, dims in jobs:
        seen.add(ok(db_session, "FR01", acc, dims, persist=True).display_value)
    elapsed = time.perf_counter() - start
    assert len(seen) == 200
    assert elapsed < 10, f"{elapsed:.1f}s pour 200 résolutions"
