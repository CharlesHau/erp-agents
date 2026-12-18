"""Charge le plan de comptes PCG-CABINET (natures + comptes) dans la base de Settings.

Source : data/referentiel/*.csv (générés par scripts/extract_referentiel.py).
Idempotent : une seconde exécution ne crée ni ne modifie rien.

Usage : python scripts/load_chart_of_accounts.py
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.core.db import get_session_factory  # noqa: E402
from app.modules.ledger.services import load_chart_of_accounts  # noqa: E402


def main() -> None:
    with get_session_factory()() as session:
        summary = load_chart_of_accounts(
            session, "PCG-CABINET", "Plan de comptes cabinet", ROOT / "data" / "referentiel"
        )
        session.commit()
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
