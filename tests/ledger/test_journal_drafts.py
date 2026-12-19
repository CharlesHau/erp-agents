"""T-009 : en-têtes de journal en brouillon, lecture, récapitulatif, statut."""
import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from tests.ledger.conftest import assert_error  # noqa: F401

BASE = "/legal-entities/FR01/journals"


def new_journal(client, entity="FR01", name="GEN", **extra):
    return client.post(f"/legal-entities/{entity}/journals", json={"journal_name": name, **extra})


def line_body(**over):
    body = {"accounting_date": "2026-07-15", "voucher_group": "P1", "currency": "EUR",
            "account": "706100", "credit": "1000.00",
            "dimensions": {"Agence": "PAR", "TypeMission": "CO_TEN"}}
    body.update(over)
    return body


def set_posted(db_session, number):
    db_session.execute(text(
        "UPDATE journal_header SET status = 'POSTED', posted_at = now() "
        "WHERE journal_number = :n"), {"n": number})


# --- Critère 1 ---------------------------------------------------------------

def test_c01_numeros_attribues_en_sequence(client, fr01_gen_journal):
    r = new_journal(client, description="Premier")
    assert r.status_code == 201, r.text
    j = r.json()
    assert j["journal_number"] == "J-000001" and j["status"] == "DRAFT"
    assert j["journal_name"] == "GEN" and j["description"] == "Premier"
    assert j["posted_at"] is None and j["line_count"] == 0
    assert new_journal(client).json()["journal_number"] == "J-000002"


def test_c01_ledger_sans_sequence_de_journal(client, fr01_gen_journal):
    r = client.patch("/legal-entities/FR01/ledger", json={"journal_sequence": None})
    assert r.status_code == 200, r.text
    assert_error(new_journal(client), 422, "REF-INVALID")


def test_c01_journal_inconnu(client, fr01_gen_journal):
    assert_error(new_journal(client, name="XXX"), 422, "REF-UNKNOWN", "journal_name")


def test_c01_liste_et_filtres(client, fr01_gen_journal, db_session):
    new_journal(client); new_journal(client)
    set_posted(db_session, "J-000002")
    r = client.get(BASE)
    assert [j["journal_number"] for j in r.json()] == ["J-000001", "J-000002"]
    r = client.get(BASE, params={"status": "DRAFT"})
    assert [j["journal_number"] for j in r.json()] == ["J-000001"]
    r = client.get(BASE, params={"status": "POSTED"})
    assert [j["journal_number"] for j in r.json()] == ["J-000002"]
    assert len(client.get(BASE, params={"journal_name": "GEN"}).json()) == 2
    assert client.get(BASE, params={"journal_name": "ZZZ"}).json() == []
    assert_error(client.get(BASE, params={"status": "FOO"}), 422, "REF-INVALID", "status")


# --- Critère 6 : lecture et récapitulatif ---------------------------------------

def test_c06_recapitulatif_ecart_affiche_sans_erreur(client, fr01_gen_journal):
    number = new_journal(client).json()["journal_number"]
    url = f"{BASE}/{number}/lines"
    assert client.post(url, json=line_body()).status_code == 201
    r = client.post(url, json=line_body(account="530000", credit=None, debit="800.00",
                                        dimensions={"Agence": "PAR", "NatureFlux": "ENC_CLI"}))
    assert r.status_code == 201, r.text
    r = client.get(f"{BASE}/{number}")
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["line_count"] == 2 and len(j["lines"]) == 2
    assert j["summary"] == [{"voucher_group": "P1", "currency": "EUR", "total_debit": "800.00",
                             "total_credit": "1000.00", "difference": "-200.00"}]


def test_c06_recapitulatif_par_piece_et_devise(client, fr01_gen_journal, fr01_draft_balanced):
    number = fr01_draft_balanced["number"]
    url = f"{BASE}/{number}/lines"
    r = client.post(url, json=line_body(voucher_group="P2", credit=None, debit="5.00",
                                        account="530000",
                                        dimensions={"Agence": "PAR", "NatureFlux": "ENC_CLI"}))
    assert r.status_code == 201, r.text
    summary = client.get(f"{BASE}/{number}").json()["summary"]
    assert {s["voucher_group"]: (s["total_debit"], s["total_credit"], s["difference"])
            for s in summary} == {"P1": ("1000.00", "1000.00", "0.00"),
                                  "P2": ("5.00", "0.00", "5.00")}
    assert all(isinstance(s["total_debit"], str) for s in summary)


def test_c06_lecture_lignes_chaines_et_provenance_recalculee(client, fr01_draft_balanced):
    j = client.get(f"{BASE}/{fr01_draft_balanced['number']}").json()
    first = j["lines"][0]
    assert first["debit"] is None and first["credit"] == "1000.00"
    assert first["display_value"] == "706100-PAR-CA01-CO_TEN-CO--999"
    assert first["account"] == "706100" and first["line_number"] == 1
    assert {d["dimension"]: d["value"] for d in first["dimensions"]}["Interco"] == "999"
    srcs = {d["dimension"]: d["source"] for d in first["dimensions"]}
    assert srcs["Interco"] == "DEFAULT" and srcs["NatureFlux"] is None
    assert j["lines"][1]["debit"] == "1000.00"


def test_c06_lecture_journal_inconnu(client, fr01_gen_journal):
    assert_error(client.get(f"{BASE}/J-999999"), 404, "REF-NOT-FOUND")


# --- Critère 8 : journal POSTED --------------------------------------------------

def test_c08_journal_valide_refuse_ajout_modif_suppression(client, db_session, fr01_draft_balanced):
    number = fr01_draft_balanced["number"]
    set_posted(db_session, number)
    url = f"{BASE}/{number}"
    assert_error(client.post(f"{url}/lines", json=line_body()), 422, "REF-INVALID")
    assert_error(client.patch(f"{url}/lines/1", json={"description": "x"}), 422, "REF-INVALID")
    assert_error(client.delete(f"{url}/lines/1"), 422, "REF-INVALID")
    assert_error(client.delete(url), 422, "REF-INVALID")
    j = client.get(url).json()
    assert j["status"] == "POSTED" and j["posted_at"] is not None and j["line_count"] == 2


def test_c08_suppression_brouillon(client, fr01_draft_balanced):
    number = fr01_draft_balanced["number"]
    assert client.delete(f"{BASE}/{number}").status_code == 204
    assert_error(client.get(f"{BASE}/{number}"), 404, "REF-NOT-FOUND")


def test_c08_numero_non_reutilise_apres_suppression(client, fr01_gen_journal):
    n1 = new_journal(client).json()["journal_number"]
    assert client.delete(f"{BASE}/{n1}").status_code == 204
    assert new_journal(client).json()["journal_number"] == "J-000002"


# --- Critère 9 : entité et journal inactif ---------------------------------------

def test_c09_journal_d_une_autre_entite_404(client, fr01_draft_balanced):
    number = fr01_draft_balanced["number"]
    for method, suffix in (("get", ""), ("delete", ""), ("get", "/lines")):
        r = getattr(client, method)(f"/legal-entities/BE01/journals/{number}{suffix}")
        assert r.status_code in (404, 405), r.text
    assert_error(client.get(f"/legal-entities/BE01/journals/{number}"), 404, "REF-NOT-FOUND")
    assert_error(client.post(f"/legal-entities/BE01/journals/{number}/lines", json=line_body()),
                 404, "REF-NOT-FOUND")
    assert_error(client.patch(f"/legal-entities/BE01/journals/{number}/lines/1",
                              json={"description": "x"}), 404, "REF-NOT-FOUND")
    assert_error(client.delete(f"/legal-entities/BE01/journals/{number}"), 404, "REF-NOT-FOUND")
    assert client.get(f"{BASE}/{number}").status_code == 200  # intact


def test_c09_entite_inconnue_404(client, fr01_gen_journal):
    assert_error(client.get("/legal-entities/ZZ99/journals"), 404, "REF-NOT-FOUND")


def test_c09_journal_inactif_creation_refusee(client, fr01_gen_journal):
    r = client.patch("/legal-entities/FR01/journal-names/GEN", json={"is_active": False})
    assert r.status_code == 200, r.text
    assert_error(new_journal(client), 422, "REF-INVALID", "journal_name")
    assert client.get(BASE).json() == []


# --- Contrôles en base (SQL brut) ------------------------------------------------

def test_sql_journal_avec_nom_de_journal_d_une_autre_entite(client, db_session, fr01_draft_balanced):
    for path, body in (
        ("number-sequences", {"code": "VCH-GEN", "name": "P", "prefix": "GEN-"}),
    ):
        assert client.post(f"/legal-entities/BE01/{path}", json=body).status_code == 201
    r = client.post("/legal-entities/BE01/journal-names", json={
        "code": "GEN", "description": "BE", "journal_type": "GENERAL",
        "voucher_sequence": "VCH-GEN"})
    assert r.status_code == 201, r.text
    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            db_session.execute(text(
                "UPDATE journal_header SET journal_name_id = ("
                " SELECT n.id FROM journal_name n JOIN legal_entity e ON e.id = n.legal_entity_id"
                " WHERE e.code = 'BE01' AND n.code = 'GEN')"))


def test_sql_statut_et_posted_at_coherents(client, db_session, fr01_draft_balanced):
    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            db_session.execute(text("UPDATE journal_header SET status = 'POSTED'"))
    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            db_session.execute(text("UPDATE journal_header SET status = 'FOO'"))


def test_sql_numero_de_journal_unique_par_entite(client, db_session, fr01_gen_journal):
    new_journal(client); new_journal(client)
    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            db_session.execute(text(
                "UPDATE journal_header SET journal_number = 'J-000001' "
                "WHERE journal_number = 'J-000002'"))
