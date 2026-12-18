"""Charge dimensions financières, valeurs, entités autorisées et règles d'axes (plan PCG-CABINET).

Prérequis : plan PCG-CABINET et entités juridiques créés.
Source : data/referentiel/*.csv (générés par scripts/extract_referentiel.py).
Idempotent : une seconde exécution ne crée ni ne modifie rien.

Usage : python scripts/load_financial_dimensions.py
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.core.db import get_session_factory  # noqa: E402
from app.modules.ledger.services import load_financial_dimensions  # noqa: E402


def main() -> None:
    with get_session_factory()() as session:
        summary = load_financial_dimensions(
            session, "PCG-CABINET", ROOT / "data" / "referentiel"
        )
        session.commit()
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
