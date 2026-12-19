"""T-009 : contrôles de ligne (combinaison, RG-02, RG-04, RG-17), PATCH, suppression."""
from decimal import Decimal

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from tests.ledger.conftest import assert_error  # noqa: F401

BASE = "/legal-entities/FR01/journals"
PAR_TM = {"Agence": "PAR", "TypeMission": "CO_TEN"}
PAR_ENC = {"Agence": "PAR", "NatureFlux": "ENC_CLI"}


def line_body(**over):
    body = {"accounting_date": "2026-07-15", "voucher_group": "P1", "currency": "EUR",
            "account": "706100", "credit": "1000.00", "dimensions": dict(PAR_TM)}
    body.update(over)
    return body


@pytest.fixture
def jr(client, fr01_gen_journal):
    """Brouillon vide ; renvoie l'URL des lignes."""
    r = client.post(BASE, json={"journal_name": "GEN"})
    assert r.status_code == 201, r.text
    return f"{BASE}/{r.json()['journal_number']}"


def add(client, jr, **over):
    return client.post(f"{jr}/lines", json=line_body(**over))


def codes(resp):
    return [e["code"] for e in resp.json()["errors"]]


def combo_count(db_session):
    return db_session.execute(text("SELECT count(*) FROM dimension_combination")).scalar()


# --- Critère 2 -----------------------------------------------------------------

def test_c02_ligne_706100_enregistree(client, jr):
    r = add(client, jr)
    assert r.status_code == 201, r.text
    j = r.json()
    assert j["display_value"] == "706100-PAR-CA01-CO_TEN-CO--999"
    assert j["line_number"] == 1 and j["credit"] == "1000.00" and j["debit"] is None
    assert j["currency"] == "EUR" and j["account"] == "706100"
    dims = {d["dimension"]: d for d in j["dimensions"]}
    assert dims["Interco"]["value"] == "999" and dims["Interco"]["source"] == "DEFAULT"
    assert dims["NatureReporting"]["value"] == "CA01"
    assert dims["LigneService"]["value"] == "CO"


def test_rg04_saisie_manuelle_bloquee_411100_puis_autorisee(client, jr):
    r = add(client, jr, account="411100", dimensions={"Agence": "PAR"}, credit=None, debit="10.00")
    assert_error(r, 422, "RG-04", "account")
    r = client.patch("/charts-of-accounts/PCG-CABINET/main-accounts/411100",
                     json={"allow_manual_entry": True})
    assert r.status_code == 200, r.text
    r = add(client, jr, account="411100", dimensions={"Agence": "PAR"}, credit=None, debit="10.00")
    assert r.status_code == 201, r.text
    assert r.json()["display_value"].startswith("411100-PAR")


@pytest.mark.parametrize("account,dims", [("512100", {"Agence": "PAR", "NatureFlux": "ENC_CLI"}),
                                          ("401100", {"Agence": "PAR"})])
def test_rg04_autres_comptes_bloques(client, jr, account, dims):
    r = add(client, jr, account=account, dimensions=dims, credit=None, debit="10.00")
    assert_error(r, 422, "RG-04")


def test_rg04_compte_inactif(client, jr):
    r = client.patch("/charts-of-accounts/PCG-CABINET/main-accounts/706100",
                     json={"is_active": False})
    assert r.status_code == 200, r.text
    assert add(client, jr).status_code == 422


def test_rg04_compte_inconnu(client, jr):
    r = add(client, jr, account="999999")
    assert r.status_code == 422 and r.json()["errors"][0]["code"] in ("REF-UNKNOWN", "RG-04")


def test_rg04_saisie_manuelle_530000_acceptee(client, jr):
    r = add(client, jr, account="530000", credit=None, debit="5.00", dimensions=PAR_ENC)
    assert r.status_code == 201, r.text


# --- Critère 3 -----------------------------------------------------------------

def test_c03_sans_agence_rg11(client, jr):
    assert_error(add(client, jr, dimensions={"TypeMission": "CO_TEN"}), 422, "RG-11")


def test_c03_agence_autre_entite_rg13(client, jr):
    assert_error(add(client, jr, dimensions={"Agence": "BRU", "TypeMission": "CO_TEN"}),
                 422, "RG-13")


def test_c03_erreurs_groupees(client, jr):
    r = add(client, jr, dimensions={"Agence": "BRU", "TypeMission": "CO_TEN"}, debit="5.00")
    assert r.status_code == 422, r.text
    c = codes(r)
    assert "RG-13" in c and "RG-02" in c and len(c) >= 2


def test_c03_axes_regles_dans_la_ligne(client, jr):
    # 512100/708800/641100... : on vérifie ici un cas O (TypeMission absent) et un cas F (NatureFlux)
    assert_error(add(client, jr, dimensions={"Agence": "PAR"}), 422, "RG-11")
    r = add(client, jr, dimensions={**PAR_TM, "NatureFlux": "ENC_CLI"})
    assert r.status_code == 422, r.text


# --- Critère 4 : RG-02 -----------------------------------------------------------

def test_c04_trop_de_decimales(client, jr):
    assert_error(add(client, jr, credit="10.005"), 422, "REF-INVALID", "credit")


def test_c04_montant_json_numerique_trop_precis(client, jr):
    r = client.post(f"{jr}/lines", json={**line_body(), "credit": 10.005})
    assert_error(r, 422, "REF-INVALID", "credit")


def test_rg02_zero_refuse(client, jr):
    assert_error(add(client, jr, credit="0"), 422, "RG-02")
    assert_error(add(client, jr, credit="0.00"), 422, "RG-02")


def test_rg02_negatif_refuse(client, jr):
    assert_error(add(client, jr, credit="-5.00"), 422, "RG-02")
    assert_error(add(client, jr, credit=None, debit="-5.00"), 422, "RG-02")


def test_rg02_debit_et_credit_refuse(client, jr):
    assert_error(add(client, jr, debit="5.00"), 422, "RG-02")


def test_rg02_ni_debit_ni_credit_refuse(client, jr):
    assert_error(add(client, jr, credit=None), 422, "RG-02")


def test_rg02_debit_seul_et_credit_seul_valides(client, jr):
    assert add(client, jr, credit=None, debit="0.01", account="530000",
               dimensions=PAR_ENC).status_code == 201
    assert add(client, jr, credit="0.01").status_code == 201


def test_rg02_montant_avec_une_decimale_accepte(client, jr):
    r = add(client, jr, credit="12.5")
    assert r.status_code == 201 and r.json()["credit"] == "12.50"


def test_rg02_devise_zero_decimale(client, jr):
    r = client.post("/currencies", json={"code": "JPY", "name": "Yen", "decimals": 0})
    assert r.status_code == 201, r.text
    assert_error(add(client, jr, currency="JPY", credit="10.5"), 422, "REF-INVALID", "credit")
    r = add(client, jr, currency="JPY", credit="10")
    assert r.status_code == 201 and r.json()["credit"] == "10"


def test_rg02_tres_grand_montant(client, jr):
    r = add(client, jr, credit="99999999999999.99")
    assert r.status_code == 201, r.text
    assert r.json()["credit"] == "99999999999999.99"
    assert_error(add(client, jr, credit="100000000000000.00"), 422, "REF-INVALID", "credit")


def test_rg02_float_refuse_au_niveau_service(db_session, jr):
    from app.core.errors import BusinessRuleViolation
    from app.modules.ledger import journals
    from datetime import date

    number = jr.rsplit("/", 1)[1]
    with pytest.raises(BusinessRuleViolation) as exc:
        journals.add_line(db_session, "FR01", number, accounting_date=date(2026, 7, 15),
                          account="706100", dimensions=dict(PAR_TM), currency="EUR",
                          credit=10.5, debit=None)
    assert exc.value.code == "REF-INVALID"


def test_c04_devise_inconnue(client, jr):
    assert_error(add(client, jr, currency="XXX"), 422, "REF-UNKNOWN", "currency")


def test_quantite_negative_refusee_et_zero_acceptee(client, jr):
    assert_error(add(client, jr, quantity="-1"), 422, "REF-INVALID", "quantity")
    r = add(client, jr, quantity="0")
    assert r.status_code == 201, r.text
    r = add(client, jr, quantity="2.5")
    assert r.status_code == 201 and r.json()["quantity"] == "2.5"


def test_proj_id_et_worker_trop_longs(client, jr):
    assert_error(add(client, jr, proj_id="X" * 21), 422, "REF-INVALID", "proj_id")
    assert_error(add(client, jr, worker="X" * 21), 422, "REF-INVALID", "worker")
    r = add(client, jr, proj_id="X" * 20, worker="W1")
    assert r.status_code == 201 and r.json()["proj_id"] == "X" * 20


# --- Critère 5 : RG-17 -----------------------------------------------------------

D418 = {"account": "418200", "credit": None, "debit": "100.00", "dimensions": {"Agence": "PAR"}}


def test_rg17_sans_date_extourne(client, jr):
    assert_error(add(client, jr, **D418), 422, "RG-17", "reversal_date")


def test_rg17_date_anterieure_ou_egale(client, jr):
    assert_error(add(client, jr, **D418, reversal_date="2026-07-14"), 422, "RG-17")
    assert_error(add(client, jr, **D418, reversal_date="2026-07-15"), 422, "RG-17")


def test_rg17_date_posterieure_acceptee(client, jr):
    r = add(client, jr, **D418, reversal_date="2026-07-16")
    assert r.status_code == 201, r.text
    assert r.json()["reversal_date"] == "2026-07-16"


def test_rg17_date_interdite_sur_autre_compte(client, jr):
    r = add(client, jr, account="606400", credit=None, debit="10.00",
            dimensions={"Agence": "PAR"}, reversal_date="2026-08-01")
    assert_error(r, 422, "REF-INVALID", "reversal_date")
    r = add(client, jr, reversal_date="2026-08-01")
    assert_error(r, 422, "REF-INVALID", "reversal_date")


def test_rg17_606400_sans_date_accepte(client, jr):
    r = add(client, jr, account="606400", credit=None, debit="10.00", dimensions={"Agence": "PAR"})
    assert r.status_code == 201, r.text


# --- Aucune combinaison orpheline -------------------------------------------------

def test_aucune_combinaison_orpheline_apres_refus(client, db_session, jr):
    before = combo_count(db_session)
    for over in (
        {"credit": "10.005"},                         # REF-INVALID
        {"debit": "5.00"},                            # RG-02
        {"reversal_date": "2026-08-01"},              # REF-INVALID (RG-17)
        {"currency": "XXX"},                          # REF-UNKNOWN
    ):
        assert add(client, jr, **over).status_code == 422
    assert add(client, jr, account="411100", dimensions={"Agence": "PAR"},
               credit=None, debit="5.00").status_code == 422  # RG-04
    assert combo_count(db_session) == before
    assert add(client, jr).status_code == 201
    assert combo_count(db_session) == before + 1
    assert add(client, jr).status_code == 201  # même combinaison réutilisée
    assert combo_count(db_session) == before + 1


# --- Critère 7 : PATCH / suppression ------------------------------------------------

def test_c07_patch_montant(client, jr):
    add(client, jr)
    r = client.patch(f"{jr}/lines/1", json={"credit": "250.50"})
    assert r.status_code == 200, r.text
    assert r.json()["credit"] == "250.50" and r.json()["display_value"].startswith("706100-PAR")


def test_c07_patch_montant_invalide_laisse_la_ligne_intacte(client, jr):
    add(client, jr)
    assert_error(client.patch(f"{jr}/lines/1", json={"credit": "1.005"}), 422, "REF-INVALID")
    assert_error(client.patch(f"{jr}/lines/1", json={"credit": "0"}), 422, "RG-02")
    assert client.get(jr).json()["lines"][0]["credit"] == "1000.00"


def test_c07_patch_credit_vers_debit(client, jr):
    add(client, jr, account="530000", dimensions=PAR_ENC)
    r = client.patch(f"{jr}/lines/1", json={"debit": "20.00"})
    assert_error(r, 422, "RG-02")  # credit toujours présent
    r = client.patch(f"{jr}/lines/1", json={"debit": "20.00", "credit": None})
    assert r.status_code == 200, r.text
    assert r.json()["debit"] == "20.00" and r.json()["credit"] is None


def test_c07_patch_dimensions_remplace(client, jr):
    add(client, jr)
    r = client.patch(f"{jr}/lines/1", json={"dimensions": {"Agence": "LYO", "TypeMission": "CO_TEN"}})
    assert r.status_code == 200, r.text
    assert r.json()["display_value"].startswith("706100-LYO")
    assert_error(client.patch(f"{jr}/lines/1", json={"dimensions": {"Agence": "BRU",
                                                                    "TypeMission": "CO_TEN"}}),
                 422, "RG-13")
    assert client.get(jr).json()["lines"][0]["display_value"].startswith("706100-LYO")


def test_c07_patch_sans_dimensions_les_reprend(client, jr):
    add(client, jr)
    r = client.patch(f"{jr}/lines/1", json={"description": "libellé"})
    assert r.status_code == 200, r.text
    assert r.json()["display_value"] == "706100-PAR-CA01-CO_TEN-CO--999"
    assert r.json()["description"] == "libellé"


def test_c07_patch_compte_sans_dimensions_vide(client, jr):
    add(client, jr)
    r = client.patch(f"{jr}/lines/1", json={"account": "530000"})
    assert r.status_code == 422, r.text  # Agence et NatureFlux requises, dimensions vidées
    assert "RG-11" in codes(r)
    r = client.patch(f"{jr}/lines/1", json={"account": "530000", "debit": "10.00", "credit": None,
                                            "dimensions": PAR_ENC})
    assert r.status_code == 200, r.text
    assert r.json()["account"] == "530000"


def test_c07_patch_date_extourne_effacee(client, jr):
    add(client, jr, **D418, reversal_date="2026-07-20")
    assert_error(client.patch(f"{jr}/lines/1", json={"reversal_date": None}), 422, "RG-17")
    assert_error(client.patch(f"{jr}/lines/1", json={"accounting_date": "2026-07-25"}),
                 422, "RG-17")
    r = client.patch(f"{jr}/lines/1", json={"accounting_date": "2026-07-10"})
    assert r.status_code == 200, r.text


def test_c07_patch_champs_obligatoires_non_nullables(client, jr):
    add(client, jr)
    for f in ("account", "currency", "accounting_date"):
        assert_error(client.patch(f"{jr}/lines/1", json={f: None}), 422, "REF-INVALID", f)


def test_c07_patch_regles_saisie_manuelle(client, jr):
    add(client, jr)
    r = client.patch(f"{jr}/lines/1", json={"account": "401100", "dimensions": {"Agence": "PAR"},
                                            "debit": "1.00", "credit": None})
    assert_error(r, 422, "RG-04")


def test_c07_patch_ligne_inconnue_404(client, jr):
    assert_error(client.patch(f"{jr}/lines/9", json={"description": "x"}), 404, "REF-NOT-FOUND")
    assert_error(client.delete(f"{jr}/lines/9"), 404, "REF-NOT-FOUND")


def test_c07_suppression_et_numerotation_stable(client, jr):
    for _ in range(3):
        assert add(client, jr).status_code == 201
    assert client.delete(f"{jr}/lines/2").status_code == 204
    assert [ln["line_number"] for ln in client.get(jr).json()["lines"]] == [1, 3]
    r = add(client, jr)
    assert r.json()["line_number"] == 4
    assert client.get(jr).json()["line_count"] == 3


def test_c07_suppression_journal_avec_lignes(client, jr):
    add(client, jr); add(client, jr)
    assert client.delete(jr).status_code == 204
    assert client.get(jr).status_code == 404


# --- Contrôles en base (SQL brut) ------------------------------------------------

def test_rg02_sql_debit_et_credit_refuses_par_la_base(client, db_session, jr):
    add(client, jr)
    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            db_session.execute(text("UPDATE journal_line SET debit = 5"))


def test_rg02_sql_zero_et_negatif_refuses_par_la_base(client, db_session, jr):
    add(client, jr)
    for stmt in ("UPDATE journal_line SET credit = 0",
                 "UPDATE journal_line SET credit = -1",
                 "UPDATE journal_line SET credit = NULL"):
        with pytest.raises(IntegrityError):
            with db_session.begin_nested():
                db_session.execute(text(stmt))


def test_rg17_sql_extourne_anterieure_refusee_par_la_base(client, db_session, jr):
    add(client, jr)
    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            db_session.execute(text("UPDATE journal_line SET reversal_date = '2026-07-01'"))


def test_sql_combinaison_d_un_autre_compte_refusee(client, db_session, jr):
    add(client, jr)
    add(client, jr, account="530000", credit=None, debit="5.00", dimensions=PAR_ENC)
    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            db_session.execute(text(
                "UPDATE journal_line SET dimension_combination_id = ("
                " SELECT c.id FROM dimension_combination c JOIN main_account a"
                "  ON a.id = c.main_account_id WHERE a.account_number = '530000')"
                " WHERE main_account_id = (SELECT id FROM main_account"
                "  WHERE account_number = '706100' LIMIT 1)"))


def test_sql_numero_de_ligne_unique(client, db_session, jr):
    add(client, jr); add(client, jr)
    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            db_session.execute(text("UPDATE journal_line SET line_number = 1"))


def test_sql_quantite_negative_refusee(client, db_session, jr):
    add(client, jr)
    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            db_session.execute(text("UPDATE journal_line SET quantity = -1"))


# --- Multi-entités ---------------------------------------------------------------

def test_multi_entites_compte_et_agence(client, jr):
    # Agence de FR01 (PAR) refusée dans une autre entité : journal BE01
    for path, body in (("number-sequences", {"code": "VCH-GEN", "name": "P", "prefix": "G-"}),
                       ("number-sequences", {"code": "JRN", "name": "J", "prefix": "BJ-"})):
        assert client.post(f"/legal-entities/BE01/{path}", json=body).status_code == 201
    assert client.patch("/legal-entities/BE01/ledger", json={"journal_sequence": "JRN"}).status_code == 200
    assert client.post("/legal-entities/BE01/journal-names", json={
        "code": "GEN", "description": "BE", "journal_type": "GENERAL",
        "voucher_sequence": "VCH-GEN"}).status_code == 201
    r = client.post("/legal-entities/BE01/journals", json={"journal_name": "GEN"})
    assert r.status_code == 201 and r.json()["journal_number"] == "BJ-000001"
    r = client.post("/legal-entities/BE01/journals/BJ-000001/lines", json=line_body())
    assert_error(r, 422, "RG-13")
