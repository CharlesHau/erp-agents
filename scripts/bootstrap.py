"""Charge le référentiel complet (et, avec --demo, les données de démonstration).

Une seule transaction : en cas d'erreur, rien n'est écrit et le code de sortie est 1.
Idempotent : une seconde exécution ne crée rien.

Usage : python scripts/bootstrap.py [--demo] [--referentiel-dir DIR] [--allow-mass-deactivation]
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.bootstrap import load_demo, load_referential  # noqa: E402
from app.core.db import get_session_factory  # noqa: E402
from app.core.errors import BusinessRuleViolation, BusinessRuleViolations  # noqa: E402


def main(argv: list[str] | None = None, session_factory=None) -> int:
    """`session_factory` : appelable sans argument renvoyant un context manager de Session
    (injectable pour les tests ; par défaut, la base configurée)."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--demo", action="store_true", help="charge aussi les données de démonstration")
    parser.add_argument("--referentiel-dir", type=Path, default=ROOT / "data" / "referentiel",
                        help="dossier des CSV du référentiel (défaut : data/referentiel)")
    parser.add_argument("--allow-mass-deactivation", action="store_true",
                        help="autorise la désactivation de plus de 10 %% des comptes actifs")
    args = parser.parse_args(argv)
    factory = session_factory or get_session_factory()
    try:
        with factory() as session:
            result = {"referential": load_referential(
                session, args.referentiel_dir,
                allow_mass_deactivation=args.allow_mass_deactivation)}
            if args.demo:
                result["demo"] = load_demo(session)
            session.commit()
    except (BusinessRuleViolation, BusinessRuleViolations) as exc:
        violations = getattr(exc, "violations", [exc])
        print("Erreur : rien n'a été écrit.", file=sys.stderr)
        for v in violations:
            print(f"  [{v.code}] {v.message}", file=sys.stderr)
        return 1
    except Exception as exc:  # noqa: BLE001 - dernier recours : message clair, sortie non nulle
        print(f"Erreur inattendue ({type(exc).__name__}) : rien n'a été écrit.\n  {exc}",
              file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
