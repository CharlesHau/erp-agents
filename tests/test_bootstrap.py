"""Tests d'acceptation de T-012 : chargement du référentiel et données de démonstration."""
import importlib.util
import re
from collections import defaultdict
from contextlib import contextmanager
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import func, select

from app.bootstrap import load_demo, load_referential
from app.core.errors import BusinessRuleViolation, BusinessRuleViolations
from app.modules.foundation import services as foundation
from app.modules.foundation.models import (
    Currency, FiscalPeriod, FiscalYear, LedgerPeriodStatus, LegalEntity,
)
from app.modules.ledger import journals
from app.modules.ledger import services as ledger
from app.modules.ledger.models import (
    ChartOfAccounts, DimensionCombinationValue, FinancialDimension,
    GeneralJournalAccountEntry, GeneralJournalEntry, JournalHeader, MainAccount,
)
from tests.ledger.csv_helpers import REF, copy_ref, edit_csv

ENTITIES = ("FR01", "BE01", "LU01", "CH01", "FR02")


@pytest.fixture
def referential(db_session):
    return load_referential(db_session, REF)


@pytest.fixture
def demo(db_session, referential):
    return load_demo(db_session)


def _entries(session, entity):
    return list(session.scalars(
        select(GeneralJournalEntry).join(LegalEntity)
        .where(LegalEntity.code == entity).order_by(GeneralJournalEntry.voucher)))


# --- Critère 1 -------------------------------------------------------------

def test_crit1_referentiel_compteurs_exacts_puis_idempotent(db_session):
    # Étant donné une base vide, quand on charge le référentiel
    s = load_referential(db_session, REF)
    # Alors les compteurs de la fiche sont respectés
    assert s["currencies"]["created"] == 3
    assert s["legal_entities"]["created"] == 5
    assert s["main_accounts"]["created"] == 168
    assert s["reporting_natures"]["created"] == 40
    assert s["fiscal_calendars"]["created"] == 1
    assert s["fiscal_years"]["created"] == 3
    assert s["ledgers"]["created"] == 5
    assert s["financial_dimensions"]["created"] == 6
    assert s["dimension_values"]["created"] == 95
    assert s["entity_authorizations"]["created"] == 33
    assert s["account_dimension_rules"]["created"] == 1008
    assert s["number_sequences"]["created"] == 15
    assert s["journal_names"]["created"] == 10
    assert s["deactivated_accounts"] == []
    # Quand on relance, alors tout est inchangé
    s2 = load_referential(db_session, REF)
    for key, val in s2.items():
        if isinstance(val, dict):
            assert val.get("created", 0) == 0, key
            assert val.get("updated", 0) == 0, key
            assert val["unchanged"] > 0, key
        else:
            assert val == [], key
    assert s2["main_accounts"]["unchanged"] == 168
    assert s2["account_dimension_rules"]["unchanged"] == 1008


def test_crit1_devises_et_entites_parametrees(db_session, referential):
    cur = {c.code: c.decimals for c in db_session.scalars(select(Currency))}
    assert cur == {"EUR": 2, "CHF": 2, "USD": 2}
    ents = {e.code: e.accounting_currency.code
            for e in db_session.scalars(select(LegalEntity))}
    assert ents == {"FR01": "EUR", "BE01": "EUR", "LU01": "EUR", "CH01": "CHF", "FR02": "EUR"}
    for code in ENTITIES:
        led = ledger.read_ledger(db_session, code)
        assert led.journal_sequence_id is not None
        names = {j.code: j.journal_type for j in ledger.list_journal_names(db_session, code)}
        assert names == {"GEN": "GENERAL", "OD": "GENERAL"}
        seqs = {q.code: q for q in ledger.list_number_sequences(db_session, code)}
        assert {k: (v.prefix, v.is_continuous) for k, v in seqs.items()} == {
            "JRN": ("J-", True), "GEN": ("GEN-", True), "OD": ("OD", True)}
        assert seqs["OD"].padding == 5


# --- Critère 2 -------------------------------------------------------------

def test_crit2_statuts_des_periodes(db_session, referential):
    rows = db_session.execute(
        select(LegalEntity.code, FiscalYear.start_date, LedgerPeriodStatus.status)
        .join(LedgerPeriodStatus, LedgerPeriodStatus.legal_entity_id == LegalEntity.id)
        .join(FiscalPeriod, FiscalPeriod.id == LedgerPeriodStatus.fiscal_period_id)
        .join(FiscalYear, FiscalYear.id == FiscalPeriod.fiscal_year_id)).all()
    assert len(rows) == 5 * 42
    expected = {date(2024, 7, 1): "CLOSED", date(2025, 7, 1): "CLOSED", date(2026, 7, 1): "OPEN"}
    per_entity = defaultdict(int)
    for code, start, status in rows:
        assert status == expected[start], (code, start)
        per_entity[code] += 1
    assert dict(per_entity) == {c: 42 for c in ENTITIES}


# --- Critère 3 -------------------------------------------------------------

def test_crit3_nombre_de_pieces_par_entite(db_session, demo):
    counts = {c: len(_entries(db_session, c)) for c in ("FR01", "BE01", "LU01", "CH01")}
    assert counts == {"FR01": 7, "BE01": 6, "LU01": 6, "CH01": 7}
    for c in ("FR01", "BE01", "LU01", "CH01"):
        assert demo["entities"][c]["status"] == "created"
        heads = db_session.scalars(
            select(JournalHeader).join(LegalEntity).where(LegalEntity.code == c)).all()
        assert heads and all(h.status == "POSTED" for h in heads)


def test_crit3_chaque_piece_equilibree_en_devise_comptable(db_session, demo):
    for code in ("FR01", "BE01", "LU01", "CH01"):
        for entry in _entries(db_session, code):
            lines = [ln for ln in entry.lines if not ln.is_statistical
                     and not ln.main_account.is_statistical]
            assert lines
            assert sum(ln.accounting_amount for ln in lines) == Decimal("0"), \
                (code, entry.voucher)


def test_crit3_piece_ch01_en_eur_convertie_au_taux_du_jour(db_session, demo):
    rates = {r.valid_from: r.rate
             for r in foundation.list_exchange_rates(db_session, "EUR", "CHF", "DEFAULT")}
    assert len(rates) == 36
    rate = rates[date(2026, 7, 1)]
    eur_lines = [ln for e in _entries(db_session, "CH01") for ln in e.lines
                 if ln.transaction_currency.code == "EUR"]
    assert len(eur_lines) == 2
    for ln in eur_lines:
        assert ln.exchange_rate == rate
        assert abs(ln.transaction_amount) == Decimal("3000.00")
        assert abs(ln.accounting_amount) == (Decimal("3000.00") * rate).quantize(Decimal("0.01"))
    # Les autres pièces CH01 sont en CHF, taux 1
    chf = [ln for e in _entries(db_session, "CH01") for ln in e.lines
           if ln.transaction_currency.code == "CHF"]
    assert chf and all(ln.exchange_rate == 1 for ln in chf)


def test_crit3_extourne_fae_datee_du_1er_aout(db_session, demo):
    for code in ("FR01", "BE01", "LU01", "CH01"):
        reversals = [e for e in _entries(db_session, code)
                     if e.reversed_entry_id is not None and e.accounting_date == date(2026, 8, 1)]
        assert len(reversals) == 1, code
        rev = reversals[0]
        origin = rev.reversed_entry
        assert origin.accounting_date == date(2026, 7, 31)
        assert {ln.main_account.account_number for ln in rev.lines} == {"418200", "706300"}
        # sens inversé
        for ln, oln in zip(rev.lines, origin.lines):
            assert ln.accounting_amount == -oln.accounting_amount


def test_crit3_contre_passation_fr01(db_session, demo):
    counter = [e for e in _entries(db_session, "FR01")
               if e.reversed_entry_id is not None and e.accounting_date == date(2026, 8, 5)]
    assert len(counter) == 1
    assert {ln.main_account.account_number for ln in counter[0].lines} == {"641100", "421000"}
    for code in ("BE01", "LU01", "CH01"):
        assert not [e for e in _entries(db_session, code)
                    if e.accounting_date == date(2026, 8, 5)]


def test_crit3_numeros_attribues_et_continus_par_sequence(db_session, demo):
    """Aucune écriture hors services : numéros de pièce et de journal attribués, sans trou."""
    for code in ("FR01", "BE01", "LU01", "CH01"):
        by_prefix = defaultdict(list)
        for e in _entries(db_session, code):
            m = re.fullmatch(r"(\D+)(\d+)", e.voucher)
            assert m, (code, e.voucher)
            by_prefix[m.group(1)].append(int(m.group(2)))
        assert set(by_prefix) <= {"GEN-", "OD"}
        for prefix, nums in by_prefix.items():
            assert sorted(nums) == list(range(1, len(nums) + 1)), (code, prefix, nums)
        heads = db_session.scalars(
            select(JournalHeader).join(LegalEntity).where(LegalEntity.code == code)).all()
        jn = sorted(int(h.journal_number.removeprefix("J-")) for h in heads)
        assert jn == list(range(1, len(jn) + 1))
        assert all(h.journal_number.startswith("J-") for h in heads)


def test_crit3_second_appel_ne_cree_rien(db_session, demo):
    before = db_session.scalar(select(func.count()).select_from(GeneralJournalEntry))
    headers = db_session.scalar(select(func.count()).select_from(JournalHeader))
    again = load_demo(db_session)
    assert again["exchange_rates"] == {"created": 0, "unchanged": 72}
    assert all(v == {"status": "unchanged"} for v in again["entities"].values())
    assert db_session.scalar(select(func.count()).select_from(GeneralJournalEntry)) == before
    assert db_session.scalar(select(func.count()).select_from(JournalHeader)) == headers
    assert before == 7 + 6 + 6 + 7


# --- Critère 4 -------------------------------------------------------------

def test_crit4_aucune_ecriture_pour_fr02(db_session, demo):
    assert "FR02" not in demo["entities"]
    assert _entries(db_session, "FR02") == []
    assert db_session.scalars(
        select(JournalHeader).join(LegalEntity).where(LegalEntity.code == "FR02")).all() == []


# --- Critère 5 -------------------------------------------------------------

def test_crit5_ledger_sur_plan_vide_refuse(db_session):
    foundation.create_currency(db_session, "EUR", "Euro", 2)
    foundation.create_legal_entity(db_session, "FR01", "France", "FR", "EUR")
    foundation.create_fiscal_calendar(db_session, "JUL-JUN", "Juillet-Juin")
    db_session.add(ChartOfAccounts(code="VIDE", name="Plan vide"))
    db_session.flush()
    with pytest.raises(BusinessRuleViolation) as exc:
        ledger.create_ledger(db_session, "FR01", "VIDE", "JUL-JUN")
    assert exc.value.code == "REF-INVALID"
    with pytest.raises(BusinessRuleViolation):
        ledger.read_ledger(db_session, "FR01")  # aucun ledger créé


# --- Critère 6 -------------------------------------------------------------

def _account(session, number):
    return session.scalar(select(MainAccount).where(MainAccount.account_number == number))


def test_crit6_compte_retire_du_csv_est_desactive_pas_supprime(db_session, demo, tmp_path):
    # Étant donné 530000, utilisé par des écritures validées
    acc = _account(db_session, "530000")
    used = db_session.scalar(select(func.count()).select_from(GeneralJournalAccountEntry)
                             .where(GeneralJournalAccountEntry.main_account_id == acc.id))
    assert used > 0
    total = db_session.scalar(select(func.count()).select_from(MainAccount))
    tmp = copy_ref(tmp_path)
    edit_csv(tmp / "main_accounts.csv",
             lambda rows: rows.__setitem__(slice(None),
                                           [r for r in rows if r["account_number"] != "530000"]))
    # Quand on recharge le plan sans ce compte
    s = ledger.load_chart_of_accounts(db_session, "PCG-CABINET", "Plan de comptes cabinet", tmp)
    # Alors il est désactivé, listé, jamais supprimé, et ses écritures restent lisibles
    assert s["deactivated"] == ["530000"]
    assert s["main_accounts"]["unchanged"] == 167
    db_session.refresh(acc)
    assert acc.is_active is False
    assert db_session.scalar(select(func.count()).select_from(MainAccount)) == total
    lines = db_session.scalars(select(GeneralJournalAccountEntry)
                               .where(GeneralJournalAccountEntry.main_account_id == acc.id)).all()
    assert len(lines) == used
    assert all(ln.main_account.account_number == "530000" for ln in lines)
    # Un second chargement identique ne le re-liste pas
    s2 = ledger.load_chart_of_accounts(db_session, "PCG-CABINET", "Plan de comptes cabinet", tmp)
    assert s2["deactivated"] == []


def test_crit6_compte_desactive_non_reactive_quand_il_revient(db_session, referential, tmp_path):
    tmp = copy_ref(tmp_path)
    edit_csv(tmp / "main_accounts.csv",
             lambda rows: rows.__setitem__(slice(None),
                                           [r for r in rows if r["account_number"] != "606400"]))
    s = ledger.load_chart_of_accounts(db_session, "PCG-CABINET", "Plan de comptes cabinet", tmp)
    assert s["deactivated"] == ["606400"]
    # Le compte réapparaît dans le CSV d'origine : comportement attendu, non réactivé
    s2 = ledger.load_chart_of_accounts(db_session, "PCG-CABINET", "Plan de comptes cabinet", REF)
    assert s2["deactivated"] == []
    assert _account(db_session, "606400").is_active is False


# --- Critère 7 -------------------------------------------------------------

def _counts(session):
    return tuple(session.scalar(select(func.count()).select_from(m)) for m in (
        Currency, LegalEntity, ChartOfAccounts, MainAccount, FiscalYear, LedgerPeriodStatus))


def test_crit7_csv_invalide_tardif_rien_n_est_ecrit(db_session, tmp_path):
    """Erreur à l'étape 7 (règles d'axes), après devises, entités, plan, ledgers et exercices."""
    before = _counts(db_session)
    tmp = copy_ref(tmp_path)
    edit_csv(tmp / "account_dimension_rules.csv", lambda rows: rows[0].update(rule="BOGUS"))
    with pytest.raises((BusinessRuleViolation, BusinessRuleViolations)):
        load_referential(db_session, tmp)
    assert _counts(db_session) == before
    # La session reste utilisable et le chargement valide aboutit ensuite
    s = load_referential(db_session, REF)
    assert s["main_accounts"]["created"] == 168


def test_crit7_csv_invalide_precoce_rien_n_est_ecrit(db_session, tmp_path):
    before = _counts(db_session)
    tmp = copy_ref(tmp_path)
    edit_csv(tmp / "main_accounts.csv", lambda rows: rows[0].update(account_type="BOGUS"))
    with pytest.raises((BusinessRuleViolation, BusinessRuleViolations)):
        load_referential(db_session, tmp)
    assert _counts(db_session) == before
    assert db_session.scalar(select(func.count()).select_from(LegalEntity)) == before[1]


def test_crit7_demo_en_erreur_n_ecrit_rien(db_session, referential, monkeypatch):
    """Une erreur au milieu de la démonstration annule aussi les entités déjà traitées."""
    import app.bootstrap as b

    real = b._entity_demo

    def boom(session, entity, currency):
        if entity == "CH01":
            raise BusinessRuleViolation("REF-INVALID", "panne simulée")
        return real(session, entity, currency)

    monkeypatch.setattr(b, "_entity_demo", boom)
    with pytest.raises(BusinessRuleViolation):
        load_demo(db_session)
    assert db_session.scalar(select(func.count()).select_from(GeneralJournalEntry)) == 0
    assert db_session.scalar(select(func.count()).select_from(JournalHeader)) == 0
    assert foundation.list_exchange_rates(db_session, "EUR", "CHF", "DEFAULT") == []


# --- Revue comptable : R1 à R3, script, dimensions --------------------------

CHART = ("PCG-CABINET", "Plan de comptes cabinet")


def _without_accounts(tmp, numbers):
    edit_csv(tmp / "main_accounts.csv",
             lambda rows: rows.__setitem__(
                 slice(None), [r for r in rows if r["account_number"] not in numbers]))


def test_r1_comptes_reapparus_inactifs_listes(db_session, referential, tmp_path):
    tmp = copy_ref(tmp_path)
    _without_accounts(tmp, {"606400", "530000"})
    ledger.load_chart_of_accounts(db_session, *CHART, tmp)
    s = ledger.load_chart_of_accounts(db_session, *CHART, REF)
    assert s["reappeared_inactive"] == ["530000", "606400"]
    assert s["deactivated"] == []
    assert _account(db_session, "530000").is_active is False
    # Le résumé du bootstrap remonte la clé ; sans compte inactif, la liste est vide
    assert load_referential(db_session, REF)["reappeared_inactive_accounts"] == [
        "530000", "606400"]


def test_r1_aucun_compte_reapparu_sur_base_saine(db_session, referential):
    assert load_referential(db_session, REF)["reappeared_inactive_accounts"] == []


def test_r2_desactivation_de_masse_refusee_sans_rien_ecrire(db_session, referential, tmp_path):
    numbers = [r["account_number"] for r in _csv_rows()][:20]  # 20/168 > 10 %
    tmp = copy_ref(tmp_path)
    _without_accounts(tmp, set(numbers))
    before = _counts(db_session)
    with pytest.raises(BusinessRuleViolation) as exc:
        ledger.load_chart_of_accounts(db_session, *CHART, tmp)
    assert exc.value.code == "REF-INVALID"
    assert "20" in exc.value.message and "168" in exc.value.message
    assert _counts(db_session) == before
    assert db_session.scalar(select(func.count()).select_from(MainAccount)
                             .where(MainAccount.is_active.is_(False))) == 0


def test_r2_desactivation_de_masse_autorisee_explicitement(db_session, referential, tmp_path):
    numbers = [r["account_number"] for r in _csv_rows()][:20]
    tmp = copy_ref(tmp_path)
    _without_accounts(tmp, set(numbers))
    s = ledger.load_chart_of_accounts(db_session, *CHART, tmp, allow_mass_deactivation=True)
    assert s["deactivated"] == sorted(numbers)


def test_r2_seuil_exact_10_pour_cent_accepte(db_session, referential, tmp_path):
    numbers = [r["account_number"] for r in _csv_rows()][:16]  # 16/168 < 10 %
    tmp = copy_ref(tmp_path)
    _without_accounts(tmp, set(numbers))
    s = ledger.load_chart_of_accounts(db_session, *CHART, tmp)
    assert len(s["deactivated"]) == 16


def _csv_rows():
    from tests.ledger.csv_helpers import read_csv
    return read_csv("main_accounts.csv")


def test_r3_demo_refusee_si_journal_reel_existant(db_session, referential):
    journals.create_journal(db_session, "FR01", "GEN", "Saisie réelle")
    before = db_session.scalar(select(func.count()).select_from(JournalHeader))
    with pytest.raises(BusinessRuleViolation) as exc:
        load_demo(db_session)
    assert exc.value.code == "REF-INVALID"
    assert "FR01" in exc.value.message
    assert db_session.scalar(select(func.count()).select_from(JournalHeader)) == before
    assert foundation.list_exchange_rates(db_session, "EUR", "CHF", "DEFAULT") == []


def test_r3_demo_deja_chargee_reste_unchanged(db_session, demo):
    s = load_demo(db_session)
    assert {e["status"] for e in s["entities"].values()} == {"unchanged"}


def test_r3_journal_reel_sur_fr02_n_empeche_pas_la_demo(db_session, referential):
    journals.create_journal(db_session, "FR02", "GEN", "Saisie réelle")
    s = load_demo(db_session)
    assert s["entities"]["FR01"]["status"] == "created"


# --- Script ---------------------------------------------------------------

def _script():
    path = Path(__file__).resolve().parent.parent / "scripts" / "bootstrap.py"
    spec = importlib.util.spec_from_file_location("bootstrap_script", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _factory(session):
    @contextmanager
    def factory():
        yield session  # session de test : le commit libère un savepoint, rien n'est persisté
    return factory


def test_script_nominal_code_0_et_json(db_session, capsys):
    code = _script().main(["--demo"], session_factory=_factory(db_session))
    assert code == 0
    out = capsys.readouterr().out
    assert '"reappeared_inactive_accounts": []' in out
    assert db_session.scalar(select(func.count()).select_from(MainAccount)) == 168


def test_script_referentiel_dir_invalide_code_1(db_session, tmp_path, capsys):
    tmp = copy_ref(tmp_path)
    edit_csv(tmp / "main_accounts.csv", lambda rows: rows[0].update(account_type="BOGUS"))
    code = _script().main(["--referentiel-dir", str(tmp)], session_factory=_factory(db_session))
    assert code == 1
    assert "Erreur" in capsys.readouterr().err
    assert db_session.scalar(select(func.count()).select_from(MainAccount)) == 0


def test_script_garde_fou_et_option_allow(db_session, referential, tmp_path, capsys):
    tmp = copy_ref(tmp_path)
    _without_accounts(tmp, {r["account_number"] for r in _csv_rows()[:20]})
    script, factory = _script(), _factory(db_session)
    assert script.main(["--referentiel-dir", str(tmp)], session_factory=factory) == 1
    assert "REF-INVALID" in capsys.readouterr().err
    assert script.main(["--referentiel-dir", str(tmp), "--allow-mass-deactivation"],
                       session_factory=factory) == 0


# --- Dimensions des lignes de démonstration ----------------------------------

def _line_dims(session, entity, account):
    """Valeurs de dimensions {dimension: valeur} de la 1re ligne de l'écriture d'honoraires."""
    line = session.scalars(
        select(GeneralJournalAccountEntry)
        .join(GeneralJournalEntry).join(LegalEntity)
        .join(MainAccount, MainAccount.id == GeneralJournalAccountEntry.main_account_id)
        .where(LegalEntity.code == entity, MainAccount.account_number == account,
               GeneralJournalEntry.accounting_date == date(2026, 7, 15))
    ).first()
    assert line is not None
    rows = session.execute(
        select(FinancialDimension.code, DimensionCombinationValue)
        .join(DimensionCombinationValue,
              DimensionCombinationValue.dimension_id == FinancialDimension.id)
        .where(DimensionCombinationValue.combination_id == line.dimension_combination_id)
    ).all()
    return {code: v.dimension_value.value for code, v in rows}


def test_dimensions_ligne_706100_fr01(db_session, demo):
    assert _line_dims(db_session, "FR01", "706100") == {
        "Agence": "PAR", "TypeMission": "CO_TEN", "LigneService": "CO",
        "NatureReporting": "CA01", "Interco": "999"}


def test_dimensions_ligne_530000_nature_flux_sans_interco(db_session, demo):
    dims = _line_dims(db_session, "FR01", "530000")
    assert dims.get("NatureFlux") == "ENC_CLI"
    assert "Interco" not in dims
