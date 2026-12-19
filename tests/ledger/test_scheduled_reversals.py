"""T-011 : extourne à date (RG-17, RG-22), critères 6 à 9."""
import pytest
from sqlalchemy import text

from tests.ledger.posting_helpers import (
    entries, error_codes, errors, new_draft, piece, post, rev, set_period,
)

B = "/legal-entities/FR01"
PAR_TM = {"Agence": "PAR", "TypeMission": "CO_TEN"}


def fae(amount="500.00", date="2026-07-31", rdate="2026-08-01", group="F"):
    return [
        {"account": "418200", "debit": amount, "dimensions": {"Agence": "PAR"},
         "reversal_date": rdate, "voucher_group": group, "accounting_date": date},
        rev(amount, account="706300", dimensions=dict(PAR_TM), reversal_date=rdate,
            voucher_group=group, accounting_date=date)]


def post_fae(client, rdate="2026-08-01", date="2026-07-31", amount="500.00"):
    n = new_draft(client, fae(amount, date, rdate), date=date)
    r = post(client, n)
    assert r.status_code == 200, r.text
    return r.json()["vouchers"][0]["voucher"]


def due(client, up_to):
    r = client.get(f"{B}/scheduled-reversals", params={"up_to": up_to})
    assert r.status_code == 200, r.text
    return r.json()


def run(client, up_to, dry_run=None):
    params = {} if dry_run is None else {"dry_run": str(dry_run).lower()}
    r = client.post(f"{B}/scheduled-reversals/run", json={"up_to": up_to}, params=params)
    assert r.status_code == 200, r.text
    return r.json()


@pytest.fixture
def ready(client, fr01_ready_to_post):
    set_period(client, 2, "OPEN")  # août 2026 ouvert explicitement
    return fr01_ready_to_post


# --- Critère 6 ---------------------------------------------------------------------

def test_c06_liste_des_extournes_dues(client, ready):
    v = post_fae(client)
    assert due(client, "2026-07-31") == []
    assert due(client, "2026-08-01") == [{
        "voucher": v, "accounting_date": "2026-07-31", "reversal_date": "2026-08-01",
        "journal_name": "GEN"}]


def test_c06_run_cree_l_extourne_a_la_date_et_est_idempotent(client, ready):
    v = post_fae(client)
    r = run(client, "2026-07-31")
    assert r["created"] == [] and r["refused"] == []
    assert [p["voucher"] for p in r["pending"]] == [v]
    r = run(client, "2026-08-01")
    assert len(r["created"]) == 1 and r["refused"] == [] and r["pending"] == []
    c = r["created"][0]
    assert c["accounting_date"] == "2026-08-01" and c["transaction_type"] == "REVERSAL"
    assert c["reverses"] == v and c["period"]["number"] == 2
    assert {ln["account"]: ln["accounting_amount"] for ln in c["lines"]} == {
        "418200": "-500.00", "706300": "500.00"}
    assert client.get(f"{B}/vouchers/{v}").json()["reversed_by"] == c["voucher"]
    assert due(client, "2026-08-31") == []
    r = run(client, "2026-08-31")
    assert r["created"] == [] and r["refused"] == [] and r["pending"] == []
    assert len(entries(client)) == 2


def test_c06_une_extourne_n_est_jamais_re_extournee(client, ready):
    post_fae(client)
    run(client, "2026-08-01")
    assert all(v["voucher"] != "GEN-000003" for v in entries(client))
    assert run(client, "2027-06-30")["created"] == []


def test_c06_piece_deja_contre_passee_manuellement_non_due(client, ready):
    v = post_fae(client)
    assert client.post(f"{B}/vouchers/{v}/reverse", json={}).status_code == 200
    assert due(client, "2026-08-31") == []
    assert run(client, "2026-08-31")["created"] == []


def test_c06_piece_sans_date_d_extourne_ignoree(client, ready):
    n = new_draft(client, piece("P1"))
    post(client, n)
    assert due(client, "2027-06-30") == []


def test_c06_extournes_d_une_autre_entite_non_listees(client, ready):
    post_fae(client)
    r = client.get("/legal-entities/FR02/scheduled-reversals", params={"up_to": "2026-12-31"})
    assert r.status_code == 200 and r.json() == []


def test_c06_up_to_obligatoire(client, ready):
    assert client.get(f"{B}/scheduled-reversals").status_code == 422


# --- Critère 7 : période fermée ----------------------------------------------------

def test_c07_periode_non_ouverte_signalee_sans_bloquer_les_autres(client, ready):
    a = post_fae(client, rdate="2026-08-01")
    b = post_fae(client, rdate="2026-07-31", date="2026-07-20")  # même mois : passe
    set_period(client, 2, "ON_HOLD")
    r = run(client, "2026-08-31")
    assert [c["reverses"] for c in r["created"]] == [b]
    assert len(r["refused"]) == 1
    ref = r["refused"][0]
    assert ref["voucher"] == a and ref["reversal_date"] == "2026-08-01"
    assert [v["code"] for v in ref["violations"]] == ["RG-12"]
    assert client.get(f"{B}/vouchers/{a}").json()["reversed_by"] is None
    set_period(client, 2, "OPEN")
    r = run(client, "2026-08-31")
    assert [c["reverses"] for c in r["created"]] == [a] and r["refused"] == []
    assert r["created"][0]["accounting_date"] == "2026-08-01"


def test_c07_refus_ne_consomme_pas_de_numero(client, ready):
    a = post_fae(client)
    set_period(client, 2, "ON_HOLD")
    run(client, "2026-08-31")
    set_period(client, 2, "OPEN")
    r = run(client, "2026-08-31")
    assert r["created"][0]["voucher"] == "GEN-000002" and r["created"][0]["reverses"] == a


# --- Critère 8 : RG-22 -------------------------------------------------------------

def test_rg22_dates_d_extourne_differentes_refusees(client, ready):
    n = new_draft(client, [
        {"account": "418200", "debit": "500.00", "dimensions": {"Agence": "PAR"},
         "reversal_date": "2026-08-01"},
        rev("500.00", account="706300", dimensions=dict(PAR_TM), reversal_date="2026-08-02")],
        date="2026-07-31")
    r = post(client, n)
    assert "RG-22" in error_codes(r)
    assert entries(client) == []


def test_rg22_meme_date_acceptee(client, ready):
    n = new_draft(client, fae(), date="2026-07-31")
    assert post(client, n).status_code == 200


def test_rg22_date_sur_une_ligne_non_encours_refusee(client, db_session, ready):
    db_session.execute(text(
        "UPDATE main_account SET requires_reversal_date = false WHERE account_number = '706300'"))
    n = new_draft(client, [
        {"account": "418200", "debit": "500.00", "dimensions": {"Agence": "PAR"},
         "reversal_date": "2026-08-01"},
        rev("500.00", account="706300", dimensions=dict(PAR_TM))], date="2026-07-31")
    codes = error_codes(post(client, n))
    assert "RG-22" in codes


def test_rg22_rien_n_est_valide_si_une_piece_viole(client, ready):
    n = new_draft(client, [
        *fae(group="OK"),
        {"account": "418200", "debit": "5.00", "dimensions": {"Agence": "PAR"},
         "reversal_date": "2026-08-01", "voucher_group": "KO", "accounting_date": "2026-07-31"},
        rev("5.00", account="706300", dimensions=dict(PAR_TM), reversal_date="2026-08-03",
            voucher_group="KO", accounting_date="2026-07-31")], date="2026-07-31")
    assert any(c == "RG-22" for c in error_codes(post(client, n)))
    assert entries(client) == []


# --- Critère 9 : dry_run -----------------------------------------------------------

def test_c09_dry_run_du_run_n_ecrit_rien(client, db_session, ready):
    a = post_fae(client, rdate="2026-08-01")
    b = post_fae(client, rdate="2026-08-02")
    r = run(client, "2026-08-31", dry_run=True)
    assert r["dry_run"] is True
    assert [c["reverses"] for c in r["created"]] == [a, b]
    assert [c["provisional"] for c in r["created"]] == [True, True]
    assert [c["voucher"] for c in r["created"]] == ["GEN-000003", "GEN-000004"]
    assert {c["journal_number"] for c in r["created"]} == {""}
    assert [e["voucher"] for e in entries(client)] == [a, b]
    assert len(due(client, "2026-08-31")) == 2
    r = run(client, "2026-08-31")
    assert [c["voucher"] for c in r["created"]] == ["GEN-000003", "GEN-000004"]
    assert all(c["provisional"] is False for c in r["created"])


def test_c09_dry_run_signale_aussi_les_refus(client, ready):
    a = post_fae(client)
    set_period(client, 2, "ON_HOLD")
    r = run(client, "2026-08-31", dry_run=True)
    assert r["created"] == [] and [x["voucher"] for x in r["refused"]] == [a]
    assert entries(client)[0]["reversed_by"] is None
