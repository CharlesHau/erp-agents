import csv
import shutil
from pathlib import Path

import pytest
from sqlalchemy import func, select

from app.core.errors import BusinessRuleViolations
from app.modules.ledger.models import ChartOfAccounts, MainAccount, ReportingNature
from app.modules.ledger.services import load_chart_of_accounts

REF = Path(__file__).resolve().parent.parent.parent / "data" / "referentiel"


def _counts(session):
    return (
        session.scalar(select(func.count()).select_from(ChartOfAccounts)),
        session.scalar(select(func.count()).select_from(ReportingNature)),
        session.scalar(select(func.count()).select_from(MainAccount)),
    )


def _copy_ref(tmp_path) -> Path:
    dest = tmp_path / "referentiel"
    shutil.copytree(REF, dest)
    return dest


def _edit_csv(path: Path, edit):
    with path.open(newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        fields, rows = reader.fieldnames, list(reader)
    for row in rows:
        edit(row)
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


def test_c01_first_load_creates_everything(db_session, loaded_chart):
    assert loaded_chart["reporting_natures"] == {"created": 40, "updated": 0, "unchanged": 0}
    assert loaded_chart["main_accounts"] == {"created": 168, "updated": 0, "unchanged": 0}
    assert _counts(db_session) == (1, 40, 168)
    headers = db_session.scalar(
        select(func.count()).select_from(ReportingNature).where(ReportingNature.is_header)
    )
    assert headers == 7


def test_c01_second_load_is_idempotent(db_session, loaded_chart):
    again = load_chart_of_accounts(db_session, "PCG-CABINET", "Plan de comptes cabinet", REF)
    assert again["reporting_natures"] == {"created": 0, "updated": 0, "unchanged": 40}
    assert again["main_accounts"] == {"created": 0, "updated": 0, "unchanged": 168}
    assert _counts(db_session) == (1, 40, 168)


EXPECTED = {
    # numéro: (type, nature, manual, control, bank, reversal, zero_closing, statistical)
    "512100": ("ASSET", None, False, False, True, False, False, False),
    "401100": ("LIABILITY", None, False, True, False, False, False, False),
    "418200": ("ASSET", None, True, False, False, True, False, False),
    "471000": ("ASSET_LIABILITY", None, True, False, False, False, True, False),
    "706100": ("REVENUE", "CA01", True, False, False, False, False, False),
    "708800": ("REVENUE", "FI17", True, False, False, False, False, False),
    "860100": ("STATISTICAL", "HE01", True, False, False, False, False, True),
    "869000": ("STATISTICAL", None, True, False, False, False, False, True),
}


@pytest.mark.parametrize("number", sorted(EXPECTED))
def test_c01_loaded_account_matches_csv(client, loaded_chart, number):
    typ, nat, manual, ctrl, bank, rev, zero, stat = EXPECTED[number]
    r = client.get(f"/charts-of-accounts/PCG-CABINET/main-accounts/{number}")
    assert r.status_code == 200, r.text
    a = r.json()
    assert (a["account_type"], a["reporting_nature"]) == (typ, nat)
    assert (a["allow_manual_entry"], a["is_control_account"], a["is_bank"]) == (manual, ctrl, bank)
    assert (a["requires_reversal_date"], a["must_be_zero_at_closing"]) == (rev, zero)
    assert a["is_statistical"] is stat
    assert a["account_class"] == number[0]


def test_c01_every_csv_account_loaded_as_in_csv(client, loaded_chart):
    with (REF / "main_accounts.csv").open(newline="", encoding="utf-8-sig") as fh:
        rows = {r["account_number"]: r for r in csv.DictReader(fh)}
    api = {
        a["account_number"]: a
        for a in client.get("/charts-of-accounts/PCG-CABINET/main-accounts").json()
    }
    assert set(api) == set(rows)
    for number, row in rows.items():
        a = api[number]
        assert a["account_type"] == row["account_type"], number
        assert a["reporting_nature"] == (row["reporting_nature"] or None), number
        assert a["allow_manual_entry"] == (row["allow_manual_entry"] == "True"), number
        assert a["is_bank"] == (row["is_bank"] == "True"), number
        assert a["party_group_code"] == (row["party_group"] or None), number


def test_load_after_name_change_counts_one_update(db_session, loaded_chart):
    acc = db_session.scalar(select(MainAccount).where(MainAccount.account_number == "512100"))
    acc.name = "Libellé modifié en base"
    db_session.flush()
    res = load_chart_of_accounts(db_session, "PCG-CABINET", "Plan de comptes cabinet", REF)
    assert res["main_accounts"] == {"created": 0, "updated": 1, "unchanged": 167}
    assert res["reporting_natures"]["updated"] == 0
    db_session.refresh(acc)
    assert acc.name != "Libellé modifié en base"


def test_load_header_nature_on_account_rejected_nothing_written(db_session, tmp_path):
    ref = _copy_ref(tmp_path)

    def edit(row):
        if row["account_number"] == "706100":
            row["reporting_nature"] = "CA00"

    _edit_csv(ref / "main_accounts.csv", edit)
    with pytest.raises(BusinessRuleViolations) as exc:
        load_chart_of_accounts(db_session, "PCG-CABINET", "Plan", ref)
    codes = [(v.code, v.field) for v in exc.value.violations] if hasattr(
        exc.value, "violations"
    ) else []
    assert ("REF-INVALID", "reporting_nature") in codes
    assert _counts(db_session) == (0, 0, 0)


def test_load_invalid_number_rejected_nothing_written(db_session, tmp_path):
    ref = _copy_ref(tmp_path)

    def edit(row):
        if row["account_number"] == "512100":
            row["account_number"] = "51210"

    _edit_csv(ref / "main_accounts.csv", edit)
    with pytest.raises(BusinessRuleViolations) as exc:
        load_chart_of_accounts(db_session, "PCG-CABINET", "Plan", ref)
    assert ("REF-INVALID", "account_number") in [
        (v.code, v.field) for v in exc.value.violations
    ]
    assert _counts(db_session) == (0, 0, 0)


def test_load_reports_all_errors_at_once(db_session, tmp_path):
    ref = _copy_ref(tmp_path)

    def edit(row):
        if row["account_number"] == "512100":
            row["account_number"] = "51210"
        if row["account_number"] == "706100":
            row["reporting_nature"] = "ZZ99"

    _edit_csv(ref / "main_accounts.csv", edit)
    with pytest.raises(BusinessRuleViolations) as exc:
        load_chart_of_accounts(db_session, "PCG-CABINET", "Plan", ref)
    codes = {v.code for v in exc.value.violations}
    assert {"REF-INVALID", "REF-UNKNOWN"} <= codes
    assert _counts(db_session) == (0, 0, 0)


def test_load_error_on_existing_chart_leaves_it_untouched(db_session, loaded_chart, tmp_path):
    ref = _copy_ref(tmp_path)

    def edit(row):
        if row["account_number"] == "512100":
            row["name"] = "Nouveau nom"
        if row["account_number"] == "706100":
            row["reporting_nature"] = "CA00"

    _edit_csv(ref / "main_accounts.csv", edit)
    with pytest.raises(BusinessRuleViolations):
        load_chart_of_accounts(db_session, "PCG-CABINET", "Plan", ref)
    acc = db_session.scalar(select(MainAccount).where(MainAccount.account_number == "512100"))
    db_session.refresh(acc)
    assert acc.name != "Nouveau nom"
    assert _counts(db_session) == (1, 40, 168)


def test_reload_keeps_manual_entry_setting_and_reports_divergence(db_session, loaded_chart):
    """La saisie manuelle est un paramétrage de l'application : le référentiel ne fournit
    que la valeur initiale, un rechargement ne l'écrase pas et signale l'écart."""
    from sqlalchemy import select

    from app.modules.ledger.models import MainAccount
    from app.modules.ledger.services import load_chart_of_accounts

    acc = db_session.scalar(select(MainAccount).where(MainAccount.account_number == "512100"))
    assert acc.allow_manual_entry is False
    acc.allow_manual_entry = True
    db_session.flush()

    summary = load_chart_of_accounts(db_session, "PCG-CABINET", "Plan de comptes cabinet")

    db_session.refresh(acc)
    assert acc.allow_manual_entry is True
    assert summary["manual_entry_divergences"] == ["512100"]
    assert summary["main_accounts"] == {"created": 0, "updated": 0, "unchanged": 168}
