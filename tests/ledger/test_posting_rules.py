"""T-010 : contrôles de validation (RG-01, 03, 05, 06, 10, 12, 18, 20, 21 et recontrôle des
lignes RG-04 / 11 / 13 / 17). Un test au moins par cas conforme et par cas violé."""
import pytest
from sqlalchemy import text

from tests.ledger.conftest import assert_error  # noqa: F401
from tests.ledger.posting_helpers import (
    add_rate, cash, entries, error_codes, errors, journal_status, new_draft, piece, post,
    rev, set_period, stat,
)

PAR_TM = {"Agence": "PAR", "TypeMission": "CO_TEN"}


# --- Critère 1 : validation nominale --------------------------------------------

def test_c01_validation_nominale(client, fr01_ready_to_post):
    n = fr01_ready_to_post["number"]
    r = post(client, n)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "POSTED" and body["dry_run"] is False
    assert len(body["vouchers"]) == 1
    v = body["vouchers"][0]
    assert v["voucher"] == "GEN-000001" and v["provisional"] is False
    assert v["accounting_date"] == "2026-07-15"
    assert v["period"] == {"fiscal_year": "2026-2027", "number": 1}
    assert v["transaction_type"] == "GENERAL" and v["journal_name"] == "GEN"
    assert v["journal_number"] == n and v["posted_at"] is not None
    lines = v["lines"]
    assert [(ln["account"], ln["transaction_amount"], ln["accounting_amount"],
             ln["exchange_rate"], ln["currency"]) for ln in lines] == [
        ("706100", "-1000.00", "-1000.00", "1", "EUR"),
        ("530000", "1000.00", "1000.00", "1", "EUR")]
    assert lines[0]["display_value"] == "706100-PAR-CA01-CO_TEN-CO--999"
    assert sum(float(ln["accounting_amount"]) for ln in lines) == 0
    assert journal_status(client, n) == "POSTED"


def test_c01_coherence_en_base(client, db_session, fr01_ready_to_post):
    """Par pièce : somme comptable des lignes financières = 0 et statistiques = 0 ; mêmes
    signes en devise de transaction et comptable ; traçabilité vers la ligne du brouillon."""
    n = new_draft(client, [
        *piece("A", amount="250.50"), *piece("B", date="2026-07-20", amount="10.00"),
        stat("860100", "7", "debit", voucher_group="A"),
        stat("869000", "7", "credit", voucher_group="A")])
    r = post(client, n)
    assert r.status_code == 200, r.text
    rows = db_session.execute(text(
        "SELECT e.voucher, a.is_statistical, a.transaction_amount, a.accounting_amount, "
        "a.journal_line_id, jl.id AS jl_id, jl.voucher_group, jl.line_number "
        "FROM general_journal_entry e JOIN general_journal_account_entry a ON a.entry_id = e.id "
        "LEFT JOIN journal_line jl ON jl.id = a.journal_line_id "
        "JOIN journal_header h ON h.id = e.journal_header_id "
        "WHERE h.journal_number = :n"), {"n": n}).all()
    assert len(rows) == 6
    sums = {}
    for voucher, is_stat, tx, acc, jl_ref, jl_id, group, _ in rows:
        assert tx != 0 and acc != 0 and (tx > 0) == (acc > 0)
        assert jl_ref is not None and jl_ref == jl_id
        sums[(voucher, is_stat)] = sums.get((voucher, is_stat), 0) + acc
    assert set(sums.values()) == {0}
    assert len({v for v, _ in sums}) == 2
    # chaque ligne validée renvoie bien à une ligne du brouillon du même groupe
    assert {r_[6] for r_ in rows} == {"A", "B"}


def test_c01_tres_grand_montant(client, fr01_ready_to_post):
    n = new_draft(client, piece("A", amount="99999999999999.99"))
    r = post(client, n)
    assert r.status_code == 200, r.text
    assert r.json()["vouchers"][0]["lines"][0]["accounting_amount"] == "-99999999999999.99"


# --- RG-01 -----------------------------------------------------------------------

def test_rg01_piece_equilibree_acceptee(client, fr01_ready_to_post):
    n = new_draft(client, [rev("100.00"), cash("60.00"), cash("40.00")])
    assert post(client, n).status_code == 200


def test_rg01_desequilibre_d_un_centime_refuse(client, fr01_ready_to_post):
    n = new_draft(client, [rev("1000.00"), cash("1000.01")])
    r = post(client, n)
    errs = errors(r)
    assert errs[0][0] == "RG-01"
    assert "[pièce P1]" in errs[0][1] and "0.01" in errs[0][1]
    assert journal_status(client, n) == "DRAFT"
    assert entries(client) == []


def test_rg01_desequilibre_credit_superieur(client, fr01_ready_to_post):
    n = new_draft(client, [rev("1000.01"), cash("1000.00")])
    assert error_codes(post(client, n)) == ["RG-01"]


def test_rg01_ligne_a_zero_refusee_a_la_saisie(client, fr01_ready_to_post):
    """RG-02 : ligne à zéro / au débit et au crédit impossible dès le brouillon, donc jamais
    présente à la validation."""
    r = client.post("/legal-entities/FR01/journals", json={"journal_name": "GEN"})
    n = r.json()["journal_number"]
    base = {"accounting_date": "2026-07-15", "voucher_group": "P1", "currency": "EUR"}
    r = client.post(f"/legal-entities/FR01/journals/{n}/lines", json={**rev("0.00"), **base})
    assert r.status_code == 422 and r.json()["errors"][0]["code"] == "RG-02"
    r = client.post(f"/legal-entities/FR01/journals/{n}/lines",
                    json={**rev("1.00"), "debit": "1.00", **base})
    assert r.status_code == 422 and r.json()["errors"][0]["code"] == "RG-02"


# --- Critère 3 / RG-18 -----------------------------------------------------------

def test_rg18_statistiques_equilibrees_entre_elles_acceptees(client, fr01_ready_to_post):
    n = new_draft(client, [*piece("P1"), stat("860100", "7", "debit"),
                           stat("869000", "7", "credit")])
    r = post(client, n)
    assert r.status_code == 200, r.text
    accounts = [(ln["account"], ln["accounting_amount"]) for ln in r.json()["vouchers"][0]["lines"]]
    assert ("860100", "7.00") in accounts and ("869000", "-7.00") in accounts


def test_rg18_equilibre_global_mais_pas_par_groupe_refuse(client, fr01_ready_to_post):
    """860100 débit 100 contre 530000 crédit... : la somme globale est nulle mais le groupe
    statistique ne s'équilibre pas."""
    n = new_draft(client, [
        rev("100.00"), cash("107.00"),               # financier : écart -7 (crédit 100)
        stat("860100", "7", "credit")])               # statistique : -7 -> compense "globalement"
    r = post(client, n)
    errs = errors(r)
    codes = [c for c, _ in errs]
    assert "RG-18" in codes
    assert "RG-01" in codes  # le financier est aussi déséquilibré de 7
    assert journal_status(client, n) == "DRAFT"


def test_rg18_statistique_seul_desequilibre(client, fr01_ready_to_post):
    n = new_draft(client, [*piece("P1"), stat("860100", "7", "debit")])
    assert error_codes(post(client, n)) == ["RG-18"]


def test_rg18_ligne_statistique_ne_compense_jamais_un_montant_financier(
        client, fr01_ready_to_post):
    n = new_draft(client, [rev("100.00"), stat("860100", "100", "debit")])
    codes = error_codes(post(client, n))
    assert "RG-01" in codes and "RG-18" in codes


# --- Critère 4 : RG-03, RG-12, RG-21 ---------------------------------------------

@pytest.mark.parametrize("date", ["2026-07-01", "2026-07-31"])
def test_rg03_premier_et_dernier_jour_de_periode_acceptes(client, fr01_ready_to_post, date):
    n = new_draft(client, piece("P1", date=date))
    r = post(client, n)
    assert r.status_code == 200, r.text
    assert r.json()["vouchers"][0]["period"]["number"] == 1


@pytest.mark.parametrize("date", ["2027-07-01", "2026-06-30"])
def test_rg03_date_hors_exercice_refusee(client, fr01_ready_to_post, date):
    n = new_draft(client, piece("P1", date=date))
    errs = errors(post(client, n))
    assert errs[0][0] == "RG-03" and "[pièce P1]" in errs[0][1]
    assert journal_status(client, n) == "DRAFT"


def test_rg03_dernier_jour_d_exercice_accepte(client, fr01_ready_to_post):
    set_period(client, 12, "OPEN")
    n = new_draft(client, piece("P1", date="2027-06-30"))
    r = post(client, n)
    assert r.status_code == 200, r.text
    assert r.json()["vouchers"][0]["period"]["number"] == 12


@pytest.mark.parametrize("status", ["ON_HOLD", "CLOSED"])
def test_rg12_periode_bloquee_refusee(client, fr01_ready_to_post, status):
    set_period(client, 2, status)
    n = new_draft(client, piece("P1", date="2026-08-01"))
    errs = errors(post(client, n))
    assert errs[0][0] == "RG-12"
    assert journal_status(client, n) == "DRAFT"


def test_rg12_periode_rouverte_acceptee(client, fr01_ready_to_post):
    set_period(client, 2, "ON_HOLD")
    n = new_draft(client, piece("P1", date="2026-08-01"))
    assert error_codes(post(client, n)) == ["RG-12"]
    set_period(client, 2, "OPEN")
    assert post(client, n).status_code == 200


def test_rg12_periode_d_une_autre_entite_ne_s_applique_pas(client, fr01_ready_to_post):
    """Juillet est ouvert pour FR01 ; la même date reste bloquée pour une entité sans période
    ouverte, sans effet sur FR01."""
    set_period(client, 1, "ON_HOLD")
    n = new_draft(client, piece("P1"))
    assert error_codes(post(client, n)) == ["RG-12"]


def test_rg21_deux_dates_dans_une_piece_refusees(client, fr01_ready_to_post):
    n = new_draft(client, [rev("100.00", accounting_date="2026-07-15"),
                           cash("100.00", accounting_date="2026-07-16")])
    errs = errors(post(client, n))
    assert errs[0][0] == "RG-21" and "[pièce P1]" in errs[0][1]
    assert journal_status(client, n) == "DRAFT"


def test_rg21_une_date_par_piece_acceptee(client, fr01_ready_to_post):
    n = new_draft(client, [*piece("A", date="2026-07-15"), *piece("B", date="2026-07-16")])
    assert post(client, n).status_code == 200


# --- Critère 5 : RG-05, RG-06 ----------------------------------------------------

@pytest.fixture
def chf(client, fr01_ready_to_post):
    add_rate(client, "CHF", "EUR", "2026-07-01", "1.0695187166")


def chf_piece(debits, credit, **kw):
    lines = [cash(d, currency="CHF") for d in debits]
    lines.append(rev(credit, currency="CHF"))
    return lines


def test_rg05_conversion_et_arrondi_au_centime(client, chf):
    n = new_draft(client, chf_piece(["100.00"], "100.00"), date="2026-07-15")
    r = post(client, n)
    assert r.status_code == 200, r.text
    lines = r.json()["vouchers"][0]["lines"]
    by = {ln["account"]: ln for ln in lines}
    assert by["530000"]["transaction_amount"] == "100.00"
    assert by["530000"]["accounting_amount"] == "106.95"   # 106.95187...
    assert by["530000"]["exchange_rate"] == "1.0695187166"
    assert by["530000"]["currency"] == "CHF"
    assert by["706100"]["transaction_amount"] == "-100.00"
    assert by["706100"]["accounting_amount"] == "-106.95"


def test_rg05_arrondi_demi_superieur_pas_bancaire(client, fr01_ready_to_post):
    add_rate(client, "CHF", "EUR", "2026-07-01", "0.5")
    n = new_draft(client, chf_piece(["0.01"], "0.01"))   # 0.005 -> 0.01 (et non 0.00)
    r = post(client, n)
    assert r.status_code == 200, r.text
    assert {ln["accounting_amount"] for ln in r.json()["vouchers"][0]["lines"]} == {"0.01", "-0.01"}


def test_rg05_arrondi_a_la_baisse_sous_la_demie(client, fr01_ready_to_post):
    add_rate(client, "CHF", "EUR", "2026-07-01", "0.499")
    n = new_draft(client, chf_piece(["0.03"], "0.03"))   # 0.01497 -> 0.01
    r = post(client, n)
    assert r.status_code == 200, r.text
    assert {ln["accounting_amount"] for ln in r.json()["vouchers"][0]["lines"]} == {"0.01", "-0.01"}


def test_rg05_sans_taux_refuse(client, fr01_ready_to_post):
    n = new_draft(client, chf_piece(["100.00"], "100.00"))
    errs = errors(post(client, n))
    assert errs[0][0] == "RG-05"
    assert journal_status(client, n) == "DRAFT"


def test_rg05_taux_posterieur_a_la_date_refuse(client, fr01_ready_to_post):
    add_rate(client, "CHF", "EUR", "2026-07-16", "1.07")
    n = new_draft(client, chf_piece(["100.00"], "100.00"), date="2026-07-15")
    assert error_codes(post(client, n))[0] == "RG-05"


def test_rg05_taux_a_la_date_exacte_de_changement(client, fr01_ready_to_post):
    add_rate(client, "CHF", "EUR", "2026-07-01", "1.00")
    add_rate(client, "CHF", "EUR", "2026-07-15", "2.00")
    avant = new_draft(client, chf_piece(["10.00"], "10.00"), date="2026-07-14")
    le_jour = new_draft(client, chf_piece(["10.00"], "10.00"), date="2026-07-15")
    r1, r2 = post(client, avant), post(client, le_jour)
    assert r1.status_code == r2.status_code == 200
    assert r1.json()["vouchers"][0]["lines"][0]["accounting_amount"] == "10.00"
    assert r2.json()["vouchers"][0]["lines"][0]["accounting_amount"] == "20.00"
    assert r2.json()["vouchers"][0]["lines"][0]["exchange_rate"] == "2"


def test_rg05_montant_converti_nul_refuse(client, fr01_ready_to_post):
    add_rate(client, "CHF", "EUR", "2026-07-01", "0.1")
    n = new_draft(client, chf_piece(["0.01"], "0.01"))   # 0.001 -> 0.00
    errs = errors(post(client, n))
    assert errs[0][0] == "RG-05"
    assert journal_status(client, n) == "DRAFT"


def test_rg06_arrondi_qui_desequilibre_la_piece(client, chf):
    """3 x 0.05 CHF -> 3 x 0.05 EUR = 0.15 ; 0.15 CHF -> 0.16 EUR : écart d'un centime."""
    n = new_draft(client, chf_piece(["0.05", "0.05", "0.05"], "0.15"))
    errs = errors(post(client, n))
    assert errs[0][0] == "RG-06" and "0.01" in errs[0][1]
    assert journal_status(client, n) == "DRAFT"


def test_rg06_piece_devise_equilibree_et_arrondis_concordants(client, chf):
    """Taux 1.0695187166. Deux pièces équilibrées en CHF (débit = crédit)."""
    # Divergence : 2 x 0.05 CHF -> 2 x 0.0535 = 2 x 0.05 EUR = 0.10 ;
    # 0.10 CHF -> 0.1070 -> 0.11 EUR. Débit 0.10 EUR contre crédit 0.11 EUR : écart 0.01 -> RG-06.
    n = new_draft(client, chf_piece(["0.05", "0.05"], "0.10"))
    assert error_codes(post(client, n)) == ["RG-06"]
    assert journal_status(client, n) == "DRAFT"
    # Concordance : 0.10 CHF -> 0.11 EUR des deux côtés (une ligne chacun) : écart nul, acceptée.
    n = new_draft(client, chf_piece(["0.10"], "0.10"))
    r = post(client, n)
    assert r.status_code == 200, r.text
    assert {ln["accounting_amount"] for ln in r.json()["vouchers"][0]["lines"]} == {
        "0.11", "-0.11"}


def test_rg06_trois_fois_33_33_chf_contre_99_99_chf(client, chf):
    """Calcul au taux 1.0695187166 : 33.33 -> 35.6471 -> 35.65, soit 3 x 35.65 = 106.95 ;
    99.99 -> 106.9412 -> 106.94. Les arrondis divergent de 0.01 -> RG-06."""
    n = new_draft(client, chf_piece(["33.33", "33.33", "33.33"], "99.99"))
    errs = errors(post(client, n))
    assert [c for c, _ in errs] == ["RG-06"] and "0.01" in errs[0][1]
    assert journal_status(client, n) == "DRAFT"


def test_rg18_piece_uniquement_statistique_equilibree_acceptee(client, fr01_ready_to_post):
    n = new_draft(client, [stat("860100", "7", "debit"), stat("869000", "7", "credit")],
                  group="S1")
    r = post(client, n)
    assert r.status_code == 200, r.text
    lines = r.json()["vouchers"][0]["lines"]
    assert sorted((ln["account"], ln["accounting_amount"]) for ln in lines) == [
        ("860100", "7.00"), ("869000", "-7.00")]


def test_multi_devises_desequilibre_par_devise_mais_equilibre_en_devise_comptable(
        client, chf):
    """Comportement réel : l'équilibre (RG-01) est contrôlé en devise comptable seulement.
    530000 débit 100.00 EUR ; 706100 crédit 93.50 CHF -> 93.50 x 1.0695187166 = 100.0000 EUR.
    Par devise de transaction : EUR +100.00 et CHF -93.50 (déséquilibrées) ; en EUR : 0.
    La pièce est acceptée (pas de contrôle d'équilibre par devise de transaction)."""
    n = new_draft(client, [cash("100.00", currency="EUR"), rev("93.50", currency="CHF")])
    r = post(client, n)
    assert r.status_code == 200, r.text
    lines = {ln["account"]: ln for ln in r.json()["vouchers"][0]["lines"]}
    assert lines["530000"]["accounting_amount"] == "100.00"
    assert lines["706100"]["accounting_amount"] == "-100.00"


def test_rg01_multi_devises_desequilibre_aussi_en_devise_comptable(client, chf):
    """93.00 CHF -> 99.47 EUR contre 100.00 EUR : écart 0.53, et devises non équilibrées
    chacune -> RG-01 (et non RG-06)."""
    n = new_draft(client, [cash("100.00", currency="EUR"), rev("93.00", currency="CHF")])
    assert error_codes(post(client, n)) == ["RG-01"]


def test_rg02_ligne_sans_debit_ni_credit_garde_fou_de_la_preparation(monkeypatch):
    """Le CHECK en base interdit une telle ligne : on construit l'objet en mémoire."""
    from datetime import date
    from decimal import Decimal
    from types import SimpleNamespace as NS

    from app.modules.ledger import journals, posting

    cur = NS(code="EUR", decimals=2)
    ln = NS(line_number=1, voucher_group="P1", accounting_date=date(2026, 7, 15),
            debit=None, credit=None, transaction_currency=cur,
            main_account=NS(account_number="706100", is_statistical=False),
            combination=NS(display_value="x"), description=None, reversal_date=None,
            proj_id=None, worker=None, quantity=None, dimension_combination_id=None)
    monkeypatch.setattr(posting, "_line_values", lambda _ln: NS(dimensions={}))
    monkeypatch.setattr(journals, "_stored_dimensions", lambda *_a: {})
    monkeypatch.setattr(journals, "collect_line_errors", lambda *_a: ([], None, None))
    period = NS(year=NS(name="2026-2027"), number=1, id=1)
    monkeypatch.setattr(posting.foundation, "get_open_period", lambda *_a: period)
    monkeypatch.setattr(posting.foundation, "get_rate", lambda *_a: Decimal(1))
    entity = NS(code="FR01", accounting_currency=cur)
    header = NS(journal_name=NS(journal_type="GENERAL", code="GEN"), journal_number="J-1")
    violations: list = []
    entries_ = posting._prepare(None, entity, header, [ln], violations)
    assert entries_ == []
    assert [v.code for v in violations] == ["RG-02"]
    assert "ni débit ni crédit" in violations[0].message


def test_rg01_desequilibre_en_devise_de_transaction_et_non_rg06(client, chf):
    n = new_draft(client, chf_piece(["100.00"], "99.00"))
    assert error_codes(post(client, n))[0] == "RG-01"


def test_rg06_pas_d_ecart_d_arrondi_automatique(client, chf, db_session):
    n = new_draft(client, chf_piece(["0.05", "0.05", "0.05"], "0.15"))
    post(client, n)
    assert db_session.execute(text("SELECT count(*) FROM general_journal_entry")).scalar() == 0


# --- Critère 6 : RG-10 -----------------------------------------------------------

def test_rg10_trois_pieces_dont_une_invalide_rien_valide(client, fr01_ready_to_post, db_session):
    n = new_draft(client, [*piece("A"), *piece("B"), rev("100.00", voucher_group="C"),
                           cash("100.01", voucher_group="C")])
    r = post(client, n)
    errs = errors(r)
    assert [c for c, _ in errs] == ["RG-01"] and "[pièce C]" in errs[0][1]
    assert journal_status(client, n) == "DRAFT"
    assert entries(client) == []
    assert db_session.execute(text("SELECT count(*) FROM general_journal_entry")).scalar() == 0
    # aucun numéro consommé : la correction donne GEN-000001
    client.delete(f"/legal-entities/FR01/journals/{n}/lines/6")
    r = client.post(f"/legal-entities/FR01/journals/{n}/lines", json={
        "accounting_date": "2026-07-15", "voucher_group": "C", "currency": "EUR",
        **cash("100.00")})
    assert r.status_code == 201, r.text
    r = post(client, n)
    assert r.status_code == 200, r.text
    assert [v["voucher"] for v in r.json()["vouchers"]] == ["GEN-000001", "GEN-000002",
                                                            "GEN-000003"]


def test_rg10_toutes_les_violations_de_toutes_les_pieces_renvoyees(client, fr01_ready_to_post):
    set_period(client, 2, "ON_HOLD")
    n = new_draft(client, [
        *piece("A"),                                                   # valide
        rev("100.00", voucher_group="B"), cash("100.01", voucher_group="B"),   # RG-01
        *piece("C", date="2026-08-05"),                                # RG-12
        rev("50.00", voucher_group="D", accounting_date="2026-07-15"),
        cash("50.00", voucher_group="D", accounting_date="2026-07-16"),        # RG-21
    ])
    errs = errors(post(client, n))
    by_code = {c: m for c, m in errs}
    assert {"RG-01", "RG-12", "RG-21"} <= set(by_code)
    assert "[pièce B]" in by_code["RG-01"] and "[pièce C]" in by_code["RG-12"]
    assert "[pièce D]" in by_code["RG-21"]
    assert not any("[pièce A]" in m for _, m in errs)
    assert journal_status(client, n) == "DRAFT"


def test_rg10_plusieurs_violations_dans_une_meme_piece(client, fr01_ready_to_post):
    n = new_draft(client, [rev("100.00", accounting_date="2026-07-15"),
                           cash("90.00", accounting_date="2026-07-16")])
    codes = error_codes(post(client, n))
    assert "RG-21" in codes and "RG-01" in codes


# --- Critère 7 : recontrôle des lignes -------------------------------------------

def test_rg04_compte_desactive_apres_saisie(client, fr01_ready_to_post):
    n = new_draft(client, piece("P1"))
    r = client.patch("/charts-of-accounts/PCG-CABINET/main-accounts/706100",
                     json={"is_active": False})
    assert r.status_code == 200, r.text
    errs = errors(post(client, n))
    assert errs[0][0] == "RG-04" and "[pièce P1, ligne 1]" in errs[0][1]
    assert journal_status(client, n) == "DRAFT"


def test_rg04_saisie_manuelle_bloquee_apres_coup(client, fr01_ready_to_post):
    n = new_draft(client, piece("P1"))
    r = client.patch("/charts-of-accounts/PCG-CABINET/main-accounts/530000",
                     json={"allow_manual_entry": False})
    assert r.status_code == 200, r.text
    errs = errors(post(client, n))
    assert errs[0][0] == "RG-04" and "ligne 2" in errs[0][1]


def test_rg04_compte_actif_et_manuel_accepte(client, fr01_ready_to_post):
    n = new_draft(client, piece("P1"))
    client.patch("/charts-of-accounts/PCG-CABINET/main-accounts/706100",
                 json={"is_active": False})
    client.patch("/charts-of-accounts/PCG-CABINET/main-accounts/706100",
                 json={"is_active": True})
    assert post(client, n).status_code == 200


def test_rg13_agence_restreinte_a_une_autre_entite_apres_saisie(client, fr01_ready_to_post):
    n = new_draft(client, piece("P1"))
    r = client.put("/financial-dimensions/Agence/values/PAR/legal-entities", json=["BE01"])
    assert r.status_code == 200, r.text
    errs = errors(post(client, n))
    assert errs[0][0] == "RG-13"
    assert journal_status(client, n) == "DRAFT"


def test_rg13_valeur_sans_restriction_acceptee(client, fr01_ready_to_post):
    n = new_draft(client, piece("P1"))
    r = client.put("/financial-dimensions/Agence/values/PAR/legal-entities", json=[])
    assert r.status_code == 200, r.text
    assert post(client, n).status_code == 200


def test_rg17_compte_d_encours_sans_date_d_extourne_apres_coup(client, db_session,
                                                              fr01_ready_to_post):
    """706100 devient un compte d'encours après la saisie : ligne sans date d'extourne."""
    n = new_draft(client, piece("P1"))
    db_session.execute(text(
        "UPDATE main_account SET requires_reversal_date = true WHERE account_number = '706100'"))
    errs = errors(post(client, n))
    assert errs[0][0] == "RG-17" and "ligne 1" in errs[0][1]


def test_rg17_date_d_extourne_valide_acceptee(client, fr01_ready_to_post):
    n = new_draft(client, [
        {"account": "418200", "debit": "100.00", "dimensions": {"Agence": "PAR"},
         "reversal_date": "2026-08-01"},
        rev("100.00", account="706300", dimensions=dict(PAR_TM), reversal_date="2026-08-01")])
    r = post(client, n)
    assert r.status_code == 200, r.text


def test_rg11_regle_d_axes_changee_apres_saisie(client, db_session, fr01_ready_to_post):
    """Agence devient FORBIDDEN sur 530000 après la saisie de la ligne."""
    n = new_draft(client, piece("P1"))
    db_session.execute(text(
        "UPDATE account_dimension_rule SET rule = 'FORBIDDEN', default_value_id = NULL, "
        "is_editable = false WHERE main_account_id = (SELECT id FROM main_account "
        "WHERE account_number = '530000') AND dimension_id = (SELECT id FROM financial_dimension "
        "WHERE name = 'Agence')"))
    errs = errors(post(client, n))
    assert errs[0][0] == "RG-11"


# --- Critère 8 : RG-20 et voucher_group ------------------------------------------

def test_rg20_entite_desactivee_refusee(client, fr01_ready_to_post):
    n = new_draft(client, piece("P1"))
    r = client.patch("/legal-entities/FR01", json={"is_active": False})
    assert r.status_code == 200, r.text
    errs = errors(post(client, n))
    assert errs[0][0] == "RG-20" and "FR01" in errs[0][1]
    r = client.patch("/legal-entities/FR01", json={"is_active": True})
    assert r.status_code == 200
    assert post(client, n).status_code == 200


def test_rg20_entite_active_acceptee_et_dry_run_aussi(client, fr01_ready_to_post):
    n = new_draft(client, piece("P1"))
    client.patch("/legal-entities/FR01", json={"is_active": False})
    assert error_codes(post(client, n, dry_run=True)) == ["RG-20"]


def _blank_groups(db_session, number, value):
    """Ligne sans groupe : seul un état déjà en base peut le produire (T-014 : la saisie
    attribue un groupe par défaut)."""
    db_session.execute(text(
        "update journal_line set voucher_group = :v where header_id = "
        "(select id from journal_header where journal_number = :n) and voucher_group <> 'A'"),
        {"v": value, "n": number})
    db_session.flush()


def test_c08_ligne_sans_voucher_group_refusee(client, db_session, fr01_ready_to_post):
    n = new_draft(client, [*piece("A"), rev("10.00", voucher_group="B"),
                           cash("10.00", voucher_group="B")])
    _blank_groups(db_session, n, None)
    errs = errors(post(client, n))
    assert errs[0][0] == "REF-INVALID" and "voucher_group" in errs[0][1]
    assert journal_status(client, n) == "DRAFT"


def test_c08_voucher_group_blanc_refuse(client, db_session, fr01_ready_to_post):
    n = new_draft(client, [rev("10.00", voucher_group="B"), cash("10.00", voucher_group="B")])
    _blank_groups(db_session, n, "  ")
    assert error_codes(post(client, n))[0] == "REF-INVALID"


def test_post_journal_inconnu_ou_vide(client, fr01_ready_to_post):
    assert client.post("/legal-entities/FR01/journals/J-999999/post").status_code == 404
    r = client.post("/legal-entities/FR01/journals", json={"journal_name": "GEN"})
    assert_error(post(client, r.json()["journal_number"]), 422, "REF-INVALID")


def test_post_entite_inconnue(client, fr01_ready_to_post):
    assert client.post("/legal-entities/ZZ99/journals/J-000001/post").status_code == 404


def test_multi_entites_journal_d_une_autre_entite(client, fr01_ready_to_post):
    """Le journal J-000001 de FR01 n'est pas validable via FR02."""
    n = fr01_ready_to_post["number"]
    r = client.post(f"/legal-entities/FR02/journals/{n}/post")
    assert r.status_code == 404
    assert journal_status(client, n) == "DRAFT"
