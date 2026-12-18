import csv
import shutil
from pathlib import Path

REF = Path(__file__).resolve().parent.parent.parent / "data" / "referentiel"


def copy_ref(tmp_path) -> Path:
    dest = tmp_path / "referentiel"
    shutil.copytree(REF, dest)
    return dest


def edit_csv(path: Path, edit):
    """edit(rows) modifie la liste de lignes (dicts) en place."""
    with path.open(newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        fields, rows = reader.fieldnames, list(reader)
    edit(rows)
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


def read_csv(name):
    with (REF / name).open(newline="", encoding="utf-8-sig") as fh:
        return list(csv.DictReader(fh))
