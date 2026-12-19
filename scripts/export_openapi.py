"""Exporte le schéma OpenAPI de l'API (sans serveur) en JSON trié.

Usage : python scripts/export_openapi.py [chemin_de_sortie]   (défaut : sortie standard)
"""

import json
import sys
from pathlib import Path

from app.main import app


def main() -> None:
    text = json.dumps(app.openapi(), indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    if len(sys.argv) > 1:
        Path(sys.argv[1]).write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)


if __name__ == "__main__":
    main()
