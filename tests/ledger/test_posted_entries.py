"""T-010 : lecture des pièces validées, RG-07 (immuabilité), seconde validation, garde du
référentiel (compte mouvementé)."""
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, IntegrityError

from app.core.errors import BusinessRuleViolations
from app.modules.ledger.services import load_chart_of_accounts
from tests.ledger.conftest import assert_error
from tests.ledger.csv_helpers import copy_ref, edit_csv
from tests.ledger.posting_helpers import (
    cash, entries, journal_status, new_draft, piece, post, rev,
)

REF = Path(__file__).resolve().parent.parent.parent / "data" / "referentiel"


@pytest.fixture
def posted(client, fr01_ready_to_post):
    r = post(client, fr01_ready_to_post["number"])
    assert r.status_code == 200, r.text
    return fr01_ready_to_post["number"]


def refused(db_session, sql, params=None):
    """Exécute `sql` dans un savepoint : doit être refusé par la base."""
    with pytest.raises((DBAPIError, IntegrityError)) as exc:
        with db_session.begin_nested():
            db_session.execute(text(sql), params or {})
    return str(exc.value)


# --- Critère 12 : lecture ----------------------------------------------------------

def test_c12_lecture_d_une_piece(client, posted):
    r = client.get("/legal-entities/FR01/vouchers/GEN-000001")
    assert r.status_code == 200, r.text
    v = r.json()
    assert v["voucher"] == "GEN-000001" and v["provisional"] is False
    assert v["accounting_date"] == "2026-07-15" and v["transaction_type"] == "GENERAL"
    assert v["journal_name"] == "GEN" and v["journal_number"] == posted
    assert v["period"] == {"fiscal_year": "2026-2027", "number": 1}
    assert [(ln["line_number"], ln["account"], ln["transaction_amount"],
             ln["accounting_amount"], ln["exchange_rate"]) for ln in v["lines"]] == [
        (1, "706100", "-1000.00", "-1000.00", "1"), (2, "530000", "1000.00", "1000.00", "1")]
    assert v["lines"][1]["display_value"] == "530000-PAR----ENC_CLI-"


def test_c12_lecture_insensible_a_la_casse_et_inconnue_404(client, posted):
    assert client.get("/legal-entities/FR01/vouchers/gen-000001").status_code == 200
    r = client.get("/legal-entities/FR01/vouchers/GEN-999999")
    assert_error(r, 404, "REF-NOT-FOUND")


def test_c12_piece_d_une_autre_entite_introuvable(client, posted):
    assert client.get("/legal-entities/FR02/vouchers/GEN-000001").status_code == 404
    assert client.get("/legal-entities/ZZ99/vouchers/GEN-000001").status_code == 404


def test_c12_liste_filtree(client, posted):
    n2 = new_draft(client, [*piece("A", date="2026-07-20", amount="50.00"),
                            {"account": "418200", "debit": "5.00",
                             "dimensions": {"Agence": "PAR"}, "reversal_date": "2026-08-01",
                             "voucher_group": "B", "accounting_date": "2026-07-25"},
                            rev("5.00", account="706300", voucher_group="B",
                                accounting_date="2026-07-25", reversal_date="2026-08-01")])
    assert post(client, n2).status_code == 200
    allv = entries(client)
    assert [v["voucher"] for v in allv] == ["GEN-000001", "GEN-000002", "GEN-000003"]
    assert [v["voucher"] for v in entries(client, from_date="2026-07-20")] == [
        "GEN-000002", "GEN-000003"]
    assert [v["voucher"] for v in entries(client, to_date="2026-07-19")] == ["GEN-000001"]
    assert [v["voucher"] for v in entries(client, from_date="2026-07-20", to_date="2026-07-20")
            ] == ["GEN-000002"]
    assert len(entries(client, journal_name="GEN")) == 3
    assert entries(client, journal_name="XXX") == []
    assert len(entries(client, transaction_type="GENERAL")) == 3
    assert entries(client, transaction_type="BANK") == []
    assert [v["voucher"] for v in entries(client, account="418200")] == ["GEN-000003"]
    assert [v["voucher"] for v in entries(client, account="706100")] == [
        "GEN-000001", "GEN-000002"]
    assert entries(client, account="999999") == []
    assert entries(client, "FR02") == []


def test_c12_liste_vide_sans_piece(client, fr01_ready_to_post):
    assert entries(client) == []


# --- Critère 10 : RG-07 -------------------------------------------------------------

def test_rg07_update_refuse_en_base(client, db_session, posted):
    refused(db_session, "UPDATE general_journal_entry SET transaction_type = 'BANK'")
    refused(db_session, "UPDATE general_journal_account_entry SET accounting_amount = 1")
    refused(db_session, "UPDATE general_journal_account_entry SET text = 'x'")
    assert client.get("/legal-entities/FR01/vouchers/GEN-000001").json()["lines"][0][
        "accounting_amount"] == "-1000.00"


def test_rg07_delete_refuse_en_base(client, db_session, posted):
    refused(db_session, "DELETE FROM general_journal_account_entry")
    refused(db_session, "DELETE FROM general_journal_entry")
    assert len(entries(client)) == 1


def test_rg07_truncate_refuse_en_base(client, db_session, posted):
    refused(db_session, "TRUNCATE general_journal_account_entry")
    refused(db_session, "TRUNCATE general_journal_entry CASCADE")
    assert len(entries(client)) == 1


def test_rg07_suppression_en_cascade_du_journal_refusee(client, db_session, posted):
    refused(db_session, "DELETE FROM journal_header WHERE journal_number = :n", {"n": posted})
    assert len(entries(client)) == 1


def test_rg07_modification_ligne_de_journal_posted_refusee_en_base(client, db_session, posted):
    refused(db_session, "UPDATE journal_line SET description = 'x'")
    refused(db_session, "UPDATE journal_line SET debit = 5 WHERE debit IS NOT NULL")
    refused(db_session, "DELETE FROM journal_line")
    refused(db_session, "UPDATE journal_header SET description = 'x'")
    refused(db_session, "UPDATE journal_header SET status = 'DRAFT'")
    assert journal_status(client, posted) == "POSTED"


def test_rg07_ligne_de_journal_brouillon_reste_modifiable(client, db_session,
                                                          fr01_ready_to_post):
    """Cas conforme : le trigger ne gèle que les journaux POSTED."""
    n = fr01_ready_to_post["number"]
    db_session.execute(text("UPDATE journal_line SET description = 'ok'"))
    r = client.patch(f"/legal-entities/FR01/journals/{n}/lines/1", json={"description": "bis"})
    assert r.status_code == 200, r.text


def test_rg07_api_modification_ligne_posted_refusee(client, posted):
    base = f"/legal-entities/FR01/journals/{posted}"
    r = client.patch(f"{base}/lines/1", json={"description": "x"})
    assert r.status_code in (409, 422), r.text
    r = client.delete(f"{base}/lines/1")
    assert r.status_code in (409, 422), r.text
    r = client.delete(base)
    assert r.status_code in (409, 422), r.text
    r = client.post(f"{base}/lines", json={
        "accounting_date": "2026-07-15", "voucher_group": "P1", "currency": "EUR", **rev("1.00")})
    assert r.status_code in (409, 422), r.text
    detail = client.get(base).json()
    assert detail["status"] == "POSTED" and len(detail["lines"]) == 2
    assert all(ln["description"] is None for ln in detail["lines"])


def test_rg07_seconde_validation_refusee(client, posted):
    r = post(client, posted)
    assert_error(r, 422, "REF-INVALID")
    assert "déjà validé" in r.json()["errors"][0]["message"]
    assert [v["voucher"] for v in entries(client)] == ["GEN-000001"]
    r = post(client, posted, dry_run=True)
    assert_error(r, 422, "REF-INVALID")


# --- Critère 11 : garde du référentiel ---------------------------------------------

def _reload(db_session, ref):
    return load_chart_of_accounts(db_session, "PCG-CABINET", "Plan de comptes cabinet", ref)


def _nature(db_session, account):
    return db_session.execute(text(
        "SELECT n.code FROM main_account a JOIN reporting_nature n ON n.id = a.reporting_nature_id "
        "WHERE a.account_number = :a"), {"a": account}).scalar()


def test_c11_nature_d_un_compte_mouvemente_refusee(client, db_session, posted, tmp_path):
    ref = copy_ref(tmp_path)

    def edit(rows):
        for row in rows:
            if row["account_number"] == "706100":
                row["reporting_nature"] = "CA23"

    edit_csv(ref / "main_accounts.csv", edit)
    with pytest.raises(BusinessRuleViolations) as exc:
        _reload(db_session, ref)
    viols = exc.value.violations
    assert viols[0].code == "REF-INVALID" and "[compte 706100]" in viols[0].message
    assert _nature(db_session, "706100") == "CA01"


def test_c11_type_d_un_compte_mouvemente_refuse(client, db_session, posted, tmp_path):
    ref = copy_ref(tmp_path)

    def edit(rows):
        for row in rows:
            if row["account_number"] == "706100":
                row["account_type"] = "LIABILITY"

    edit_csv(ref / "main_accounts.csv", edit)
    with pytest.raises(BusinessRuleViolations) as exc:
        _reload(db_session, ref)
    assert any("[compte 706100]" in v.message for v in exc.value.violations)
    assert db_session.execute(text(
        "SELECT account_type FROM main_account WHERE account_number = '706100'")
    ).scalar() == "REVENUE"


def test_c11_refus_n_ecrit_rien_meme_pour_les_autres_comptes(client, db_session, posted,
                                                              tmp_path):
    ref = copy_ref(tmp_path)

    def edit(rows):
        for row in rows:
            if row["account_number"] == "706100":
                row["reporting_nature"] = "CA23"
            if row["account_number"] == "706500":
                row["name"] = "Nom modifié"

    edit_csv(ref / "main_accounts.csv", edit)
    with pytest.raises(BusinessRuleViolations):
        _reload(db_session, ref)
    assert db_session.execute(text(
        "SELECT name FROM main_account WHERE account_number = '706500'")
    ).scalar() != "Nom modifié"


def test_c11_nature_d_un_compte_jamais_mouvemente_acceptee(client, db_session, posted, tmp_path):
    ref = copy_ref(tmp_path)

    def edit(rows):
        for row in rows:
            if row["account_number"] == "706500":
                row["reporting_nature"] = "CA24"

    edit_csv(ref / "main_accounts.csv", edit)
    res = _reload(db_session, ref)
    assert res["main_accounts"]["updated"] == 1
    assert _nature(db_session, "706500") == "CA24"
    assert _nature(db_session, "706100") == "CA01"


def test_c11_rechargement_identique_apres_ecriture_accepte(client, db_session, posted):
    res = _reload(db_session, REF)
    assert res["main_accounts"]["updated"] == 0 and res["main_accounts"]["created"] == 0


def test_c11_changement_de_libelle_d_un_compte_mouvemente_accepte(client, db_session, posted,
                                                                   tmp_path):
    ref = copy_ref(tmp_path)

    def edit(rows):
        for row in rows:
            if row["account_number"] == "706100":
                row["name"] = "Honoraires récurrents (modifié)"

    edit_csv(ref / "main_accounts.csv", edit)
    assert _reload(db_session, ref)["main_accounts"]["updated"] == 1


# --- Multi-pièces : RG-13 Interco ------------------------------------------------------

def test_rg13_interco_fr01_dans_fr01_refuse_puis_accepte_apres_autorisation(
        client, fr01_ready_to_post):
    lines = [
        {"account": "641100", "debit": "100.00",
         "dimensions": {"Agence": "PAR", "Interco": "FR01"}},
        cash("100.00", side="credit")]
    n = client.post("/legal-entities/FR01/journals", json={"journal_name": "GEN"}).json()[
        "journal_number"]
    base = {"accounting_date": "2026-07-15", "voucher_group": "P1", "currency": "EUR"}
    r = client.post(f"/legal-entities/FR01/journals/{n}/lines", json={**base, **lines[0]})
    assert r.status_code == 422 and r.json()["errors"][0]["code"] == "RG-13"
    r = client.put("/financial-dimensions/Interco/values/FR01/legal-entities",
                   json=["FR01", "FR02", "BE01", "LU01", "CH01"])
    assert r.status_code == 200, r.text
    for ln in lines:
        r = client.post(f"/legal-entities/FR01/journals/{n}/lines", json={**base, **ln})
        assert r.status_code == 201, r.text
    r = post(client, n)
    assert r.status_code == 200, r.text
