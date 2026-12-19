"""T-011 : contre-passation (RG-07, RG-12, RG-20), critères 1 à 5, 9 et 10."""
from decimal import Decimal

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, IntegrityError

from tests.ledger.conftest import assert_error
from tests.ledger.posting_helpers import (
    add_rate, cash, entries, journal_status, new_draft, piece, post, rev, set_period,
)

V = "/legal-entities/FR01/vouchers"


@pytest.fixture
def posted(client, fr01_ready_to_post):
    r = post(client, fr01_ready_to_post["number"])
    assert r.status_code == 200, r.text
    set_period(client, 2, "OPEN")  # août 2026 ouvert explicitement
    return fr01_ready_to_post["number"]


def reverse(client, voucher="GEN-000001", dry_run=None, **body):
    params = {} if dry_run is None else {"dry_run": str(dry_run).lower()}
    return client.post(f"{V}/{voucher}/reverse", json=body, params=params)


def get(client, voucher):
    r = client.get(f"{V}/{voucher}")
    assert r.status_code == 200, r.text
    return r.json()


def sums_by_account(db_session, vouchers):
    rows = db_session.execute(text(
        "SELECT m.account_number, sum(a.accounting_amount) "
        "FROM general_journal_account_entry a "
        "JOIN general_journal_entry e ON e.id = a.entry_id "
        "JOIN main_account m ON m.id = a.main_account_id "
        "WHERE e.voucher = ANY(:v) GROUP BY m.account_number"), {"v": list(vouchers)}).all()
    return {a: Decimal(s) for a, s in rows}


def refused(db_session, sql, params=None):
    with pytest.raises((DBAPIError, IntegrityError)) as exc:
        with db_session.begin_nested():
            db_session.execute(text(sql), params or {})
    return str(exc.value)


# --- Critère 1 ---------------------------------------------------------------------

def test_c01_contre_passation_nominale(client, db_session, posted):
    r = reverse(client)
    assert r.status_code == 200, r.text
    v = r.json()
    assert v["voucher"] == "GEN-000002" and v["provisional"] is False
    assert v["transaction_type"] == "REVERSAL"
    assert v["accounting_date"] == "2026-07-15"
    assert v["reverses"] == "GEN-000001"
    by = {ln["account"]: ln for ln in v["lines"]}
    assert by["706100"]["accounting_amount"] == "1000.00"
    assert by["706100"]["transaction_amount"] == "1000.00"
    assert by["530000"]["accounting_amount"] == "-1000.00"
    assert by["530000"]["transaction_amount"] == "-1000.00"
    assert get(client, "GEN-000002")["reverses"] == "GEN-000001"


def test_c01_origine_inchangee_et_reversed_by(client, posted):
    before = get(client, "GEN-000001")
    assert before["reversed_by"] is None and before["reverses"] is None
    assert reverse(client).status_code == 200
    after = get(client, "GEN-000001")
    assert after.pop("reversed_by") == "GEN-000002"
    before.pop("reversed_by")
    assert after == before


def test_c01_somme_par_compte_nulle_et_piece_equilibree_en_base(client, db_session, posted):
    assert reverse(client).status_code == 200
    sums = sums_by_account(db_session, ["GEN-000001", "GEN-000002"])
    assert sums == {"706100": Decimal("0"), "530000": Decimal("0")}
    only = sums_by_account(db_session, ["GEN-000002"])
    assert sum(only.values()) == Decimal("0")
    row = db_session.execute(text(
        "SELECT e.transaction_type, o.voucher FROM general_journal_entry e "
        "JOIN general_journal_entry o ON o.id = e.reversed_entry_id "
        "WHERE e.voucher = 'GEN-000002'")).one()
    assert tuple(row) == ("REVERSAL", "GEN-000001")


def test_c01_lignes_miroirs_et_journal_de_contre_passation(client, db_session, posted):
    r = reverse(client, text="Annulation test")
    assert r.status_code == 200, r.text
    assert {ln["text"] for ln in r.json()["lines"]} == {"Annulation test"}
    jn = r.json()["journal_number"]
    assert jn and jn != posted
    d = client.get(f"/legal-entities/FR01/journals/{jn}").json()
    assert d["status"] == "POSTED"
    assert "Contre-passation de GEN-000001" in d["description"]
    assert {ln["voucher_group"] for ln in d["lines"]} == {"REVERSAL"}
    assert all(ln.get("reversal_date") is None for ln in d["lines"])
    # les comptes et dimensions sont identiques à ceux de l'origine
    orig = {ln["account"]: ln["display_value"] for ln in get(client, "GEN-000001")["lines"]}
    mirror = {ln["account"]: ln["display_value"] for ln in r.json()["lines"]}
    assert orig == mirror


def test_c01_liste_expose_reverses_et_reversed_by(client, posted):
    reverse(client)
    by = {v["voucher"]: v for v in entries(client)}
    assert by["GEN-000001"]["reversed_by"] == "GEN-000002"
    assert by["GEN-000002"]["reverses"] == "GEN-000001"
    assert by["GEN-000002"]["reversed_by"] is None
    assert [v["voucher"] for v in entries(client, transaction_type="REVERSAL")] == ["GEN-000002"]


def test_c01_piece_inconnue_ou_autre_entite_404(client, posted):
    assert reverse(client, "GEN-000099").status_code == 404
    r = client.post("/legal-entities/FR02/vouchers/GEN-000001/reverse", json={})
    assert r.status_code == 404


# --- Critère 2 : RG-07 -------------------------------------------------------------

def test_rg07_seconde_contre_passation_refusee(client, posted):
    assert reverse(client).status_code == 200
    r = reverse(client)
    assert_error(r, 422, "RG-07", "voucher")
    assert [v["voucher"] for v in entries(client)] == ["GEN-000001", "GEN-000002"]


def test_rg07_contre_passation_d_une_contre_passation_refusee(client, posted):
    assert reverse(client).status_code == 200
    r = reverse(client, "GEN-000002")
    assert_error(r, 422, "RG-07", "voucher")
    assert len(entries(client)) == 2


def test_rg07_origine_non_contre_passee_acceptee(client, posted):
    """Cas valide : une pièce jamais contre-passée l'est une fois."""
    assert reverse(client).status_code == 200


def test_c02_refus_ne_consomme_aucun_numero(client, posted):
    reverse(client)
    assert reverse(client).status_code == 422
    n2 = new_draft(client, piece("P1"))
    assert post(client, n2).json()["vouchers"][0]["voucher"] == "GEN-000003"


# --- Critère 3 ---------------------------------------------------------------------

def test_c03_date_ulterieure_dans_aout(client, posted):
    r = reverse(client, accounting_date="2026-08-05")
    assert r.status_code == 200, r.text
    v = r.json()
    assert v["accounting_date"] == "2026-08-05"
    assert v["period"] == {"fiscal_year": v["period"]["fiscal_year"], "number": 2}


def test_c03_date_anterieure_refusee(client, posted):
    r = reverse(client, accounting_date="2026-06-30")
    assert_error(r, 422, "REF-INVALID", "accounting_date")
    assert len(entries(client)) == 1


def test_c03_meme_jour_que_l_origine_accepte_et_veille_refusee(client, posted):
    assert_error(reverse(client, accounting_date="2026-07-14"), 422, "REF-INVALID")
    assert reverse(client, accounting_date="2026-07-15").status_code == 200


def test_rg12_periode_d_aout_en_attente_refusee(client, posted):
    set_period(client, 2, "ON_HOLD")
    r = reverse(client, accounting_date="2026-08-05")
    assert_error(r, 422, "RG-12")
    assert len(entries(client)) == 1


def test_rg12_periode_fermee_refusee(client, posted):
    set_period(client, 2, "CLOSED")
    assert_error(reverse(client, accounting_date="2026-08-05"), 422, "RG-12")


def test_rg12_periode_de_l_origine_fermee_refuse_la_contre_passation_du_meme_jour(client, posted):
    set_period(client, 1, "ON_HOLD")
    assert_error(reverse(client), 422, "RG-12")
    assert reverse(client, accounting_date="2026-08-01").status_code == 200


def test_c03_date_hors_exercice_refusee(client, posted):
    r = reverse(client, accounting_date="2027-07-01")
    assert r.status_code == 422, r.text


def test_c03_violations_groupees(client, posted):
    set_period(client, 1, "ON_HOLD")
    r = reverse(client, accounting_date="2026-07-10")
    assert r.status_code == 422
    codes = [e["code"] for e in r.json()["errors"]]
    assert "REF-INVALID" in codes


def test_rg20_entite_desactivee_refusee(client, posted):
    assert client.patch("/legal-entities/FR01", json={"is_active": False}).status_code == 200
    r = reverse(client)
    assert_error(r, 422, "RG-20")


def test_rg20_entite_active_acceptee(client, posted):
    assert reverse(client).status_code == 200


# --- Critère 4 : devise ------------------------------------------------------------

def test_c04_taux_change_entre_les_deux_dates_montants_exactement_opposes(
        client, fr01_ready_to_post):
    add_rate(client, "CHF", "EUR", "2026-07-01", "1.0695187166")
    add_rate(client, "CHF", "EUR", "2026-08-01", "1.2")
    set_period(client, 2, "OPEN")
    n = new_draft(client, [cash("100.00", currency="CHF"), rev("33.33", currency="CHF"),
                           rev("66.67", currency="CHF")])
    origin = post(client, n)
    assert origin.status_code == 200, origin.text
    ov = origin.json()["vouchers"][0]
    r = reverse(client, ov["voucher"], accounting_date="2026-08-05")
    assert r.status_code == 200, r.text
    mv = r.json()
    assert len(mv["lines"]) == len(ov["lines"]) == 3
    for o, m in zip(ov["lines"], mv["lines"]):
        assert o["account"] == m["account"] and o["line_number"] == m["line_number"]
        assert Decimal(m["accounting_amount"]) == -Decimal(o["accounting_amount"])
        assert Decimal(m["transaction_amount"]) == -Decimal(o["transaction_amount"])
        assert m["exchange_rate"] == o["exchange_rate"] == "1.0695187166"
        assert m["currency"] == "CHF"


def test_c04_somme_en_base_nulle_apres_changement_de_taux(client, db_session,
                                                           fr01_ready_to_post):
    add_rate(client, "CHF", "EUR", "2026-07-01", "1.0695187166")
    add_rate(client, "CHF", "EUR", "2026-07-20", "0.9")
    n = new_draft(client, [cash("100.00", currency="CHF"), rev("100.00", currency="CHF")])
    v = post(client, n).json()["vouchers"][0]["voucher"]
    m = reverse(client, v, accounting_date="2026-07-25").json()["voucher"]
    assert set(sums_by_account(db_session, [v, m]).values()) == {Decimal("0")}


# --- Critère 5 : paramétrage changé -------------------------------------------------

def test_c05_agence_restreinte_apres_validation_contre_passation_possible(client, posted):
    r = client.put("/financial-dimensions/Agence/values/PAR/legal-entities", json=["BE01"])
    assert r.status_code == 200, r.text
    # la valeur n'est plus utilisable en saisie dans FR01...
    n = new_draft(client, [], )
    r = client.post(f"/legal-entities/FR01/journals/{n}/lines", json={
        "accounting_date": "2026-07-15", "voucher_group": "X", "currency": "EUR", **rev("1.00")})
    assert r.status_code == 422, r.text
    # ... mais la contre-passation reste possible.
    r = reverse(client)
    assert r.status_code == 200, r.text
    assert r.json()["lines"][0]["display_value"] == get(client, "GEN-000001")["lines"][0][
        "display_value"]


# --- Critère 9 : dry_run -----------------------------------------------------------

def test_c09_dry_run_ne_cree_rien_ni_numero(client, db_session, posted):
    before = db_session.execute(text("SELECT count(*) FROM journal_header")).scalar()
    r = reverse(client, dry_run=True)
    assert r.status_code == 200, r.text
    v = r.json()
    assert v["provisional"] is True and v["journal_number"] == ""
    assert v["voucher"] == "GEN-000002" and v["reverses"] == "GEN-000001"
    assert v["transaction_type"] == "REVERSAL"
    assert {ln["account"]: ln["accounting_amount"] for ln in v["lines"]} == {
        "706100": "1000.00", "530000": "-1000.00"}
    assert [e["voucher"] for e in entries(client)] == ["GEN-000001"]
    assert get(client, "GEN-000001")["reversed_by"] is None
    assert db_session.execute(text("SELECT count(*) FROM journal_header")).scalar() == before
    # le numéro n'a pas été consommé
    r = reverse(client)
    assert r.json()["voucher"] == "GEN-000002"


def test_c09_dry_run_applique_les_controles(client, posted):
    reverse(client)
    assert_error(reverse(client, dry_run=True), 422, "RG-07")
    assert_error(reverse(client, "GEN-000002", dry_run=True, accounting_date="2026-06-01"),
                 422, "RG-07")


# --- Critère 10 : immuabilité ------------------------------------------------------

def test_c10_contre_passation_immuable_en_base(client, db_session, posted):
    assert reverse(client).status_code == 200
    refused(db_session, "UPDATE general_journal_entry SET accounting_date = '2026-07-20' "
                        "WHERE voucher = 'GEN-000002'")
    refused(db_session, "UPDATE general_journal_entry SET reversed_entry_id = NULL "
                        "WHERE voucher = 'GEN-000002'")
    refused(db_session, "UPDATE general_journal_entry SET reversed_entry_id = NULL "
                        "WHERE voucher = 'GEN-000001'")
    refused(db_session, "DELETE FROM general_journal_entry WHERE voucher = 'GEN-000002'")
    refused(db_session, "UPDATE general_journal_account_entry SET accounting_amount = 1 "
                        "WHERE entry_id = (SELECT id FROM general_journal_entry "
                        "WHERE voucher = 'GEN-000002')")
    refused(db_session, "DELETE FROM general_journal_account_entry WHERE entry_id = "
                        "(SELECT id FROM general_journal_entry WHERE voucher = 'GEN-000002')")
    assert len(entries(client)) == 2


def test_c10_journal_miroir_posted_et_lignes_non_modifiables(client, db_session, posted):
    jn = reverse(client).json()["journal_number"]
    assert journal_status(client, jn) == "POSTED"
    base = f"/legal-entities/FR01/journals/{jn}"
    assert client.patch(f"{base}/lines/1", json={"description": "x"}).status_code in (409, 422)
    assert client.delete(f"{base}/lines/1").status_code in (409, 422)
    assert client.delete(base).status_code in (409, 422)
    refused(db_session, "UPDATE journal_line SET description = 'x' WHERE header_id = "
                        "(SELECT id FROM journal_header WHERE journal_number = :n)", {"n": jn})
    refused(db_session, "UPDATE journal_header SET status = 'DRAFT' WHERE journal_number = :n",
            {"n": jn})
    assert journal_status(client, jn) == "POSTED"


# --- Séquences ---------------------------------------------------------------------

def test_c01_journal_name_different_utilise_sa_sequence(client, posted):
    r = client.post("/legal-entities/FR01/number-sequences",
                    json={"code": "VCH-OD", "name": "OD", "prefix": "OD-"})
    assert r.status_code == 201, r.text
    r = client.post("/legal-entities/FR01/journal-names", json={
        "code": "OD", "description": "OD", "journal_type": "GENERAL",
        "voucher_sequence": "VCH-OD"})
    assert r.status_code == 201, r.text
    r = reverse(client, journal_name="OD")
    assert r.status_code == 200, r.text
    assert r.json()["voucher"] == "OD-000001" and r.json()["journal_name"] == "OD"
    assert reverse(client, "GEN-000001", journal_name="XX").status_code == 404
