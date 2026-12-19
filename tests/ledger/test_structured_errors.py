"""T-018 : erreurs structurées (`line_number`, `voucher_group`) et date d'extourne sur la
pièce validée. Évolution additive : les messages et le préfixe texte sont inchangés."""
import pytest

from app.bootstrap import load_demo, load_referential
from tests.ledger.csv_helpers import REF
from tests.ledger.posting_helpers import BASE, cash, new_draft, piece, post, rev


def _errs(resp):
    assert resp.status_code == 422, resp.text
    return resp.json()["errors"]


# --- Critère 1 : validation -----------------------------------------------------

def test_c1_erreur_de_piece_dates_differentes(client, fr01_ready_to_post):
    n = new_draft(client, [rev("100.00", voucher_group="A"), cash("100.00", voucher_group="A")])
    r = client.patch(f"{BASE}/journals/{n}/lines/2", json={"accounting_date": "2026-07-16"})
    assert r.status_code == 200, r.text
    errs = _errs(post(client, n))
    piece_errs = [e for e in errs if e["code"] == "RG-21"]
    assert piece_errs and all(e["voucher_group"] == "A" and "line_number" not in e
                              for e in piece_errs)
    assert all(e["message"].startswith("[pièce A") for e in piece_errs)


def test_c1_erreur_de_ligne_recontrolee(client, db_session, fr01_ready_to_post):
    from sqlalchemy import text
    n = new_draft(client, [*piece("A"), *piece("B", amount="50.00")])
    db_session.execute(text(
        "UPDATE main_account SET allow_manual_entry = false WHERE account_number = '530000'"))
    errs = _errs(post(client, n))
    line_errs = [e for e in errs if e["code"] == "RG-04"]
    assert sorted((e["voucher_group"], e["line_number"]) for e in line_errs) == [
        ("A", 2), ("B", 4)]
    for e in line_errs:
        assert e["message"].startswith(f"[pièce {e['voucher_group']}, ligne {e['line_number']}] ")


def test_c1_dry_run_identique(client, db_session, fr01_ready_to_post):
    from sqlalchemy import text
    n = new_draft(client, piece("A"))
    db_session.execute(text(
        "UPDATE main_account SET allow_manual_entry = false WHERE account_number = '530000'"))
    errs = _errs(post(client, n, dry_run=True))
    assert [(e["voucher_group"], e["line_number"]) for e in errs if e["code"] == "RG-04"] == [
        ("A", 2)]


def test_c1_desequilibre_porte_voucher_group_seul(client, fr01_ready_to_post):
    n = new_draft(client, [rev("100.00"), cash("90.00")], group="Z9")
    errs = _errs(post(client, n))
    unbalanced = [e for e in errs if e["code"] == "RG-01"]
    assert len(unbalanced) == 1
    assert unbalanced[0]["voucher_group"] == "Z9"
    assert "line_number" not in unbalanced[0]
    assert unbalanced[0]["message"].startswith("[pièce Z9] ")


# --- Critère 2 : saisie de ligne ------------------------------------------------

def test_c2_post_ligne_line_number_nul(client, fr01_ready_to_post):
    n = new_draft(client, [])
    body = {"accounting_date": "2026-07-15", "voucher_group": "A", "currency": "XXX",
            **rev("100.00")}
    errs = _errs(client.post(f"{BASE}/journals/{n}/lines", json=body))
    assert errs and all(e.get("line_number") is None for e in errs)


def test_c2_patch_ligne_line_number_egal_n(client, fr01_ready_to_post):
    n = new_draft(client, piece("A"))
    errs = _errs(client.patch(f"{BASE}/journals/{n}/lines/2", json={"currency": "XXX"}))
    assert errs and all(e["line_number"] == 2 for e in errs)
    errs = _errs(client.patch(f"{BASE}/journals/{n}/lines/1", json={"currency": "XXX"}))
    assert all(e["line_number"] == 1 for e in errs)


# --- Critère 3 : date d'extourne de la pièce -------------------------------------

def test_c3_piece_fae_de_la_demo(db_session, client):
    load_referential(db_session, REF)
    load_demo(db_session)
    entries = client.get(f"{BASE}/general-journal-entries",
                         params={"from_date": "2026-07-31", "to_date": "2026-07-31"}).json()
    fae = [e for e in entries if any(ln["account"] == "418200" for ln in e["lines"])]
    assert len(fae) == 1
    voucher = client.get(f"{BASE}/vouchers/{fae[0]['voucher']}").json()
    assert voucher["reversal_date"] == "2026-08-01"
    assert [ln["reversal_date"] for ln in voucher["lines"]] == ["2026-08-01", "2026-08-01"]
    assert fae[0]["reversal_date"] == "2026-08-01"
    # pièce sans extourne : nul
    other = next(e for e in entries if e["voucher"] != fae[0]["voucher"])
    assert other["reversal_date"] is None
    assert all(ln["reversal_date"] is None for ln in other["lines"])


@pytest.mark.parametrize("dry_run", [True, False])
def test_c3_validation_expose_reversal_date_nulle(client, fr01_ready_to_post, dry_run):
    n = new_draft(client, piece("A"))
    v = post(client, n, dry_run=dry_run).json()["vouchers"][0]
    assert v["reversal_date"] is None
    assert all(ln["reversal_date"] is None for ln in v["lines"])
