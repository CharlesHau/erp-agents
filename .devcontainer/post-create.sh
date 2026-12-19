#!/usr/bin/env bash
# Installation du Codespace : attend la base, installe, migre, charge la démonstration.
set -euo pipefail
cd "$(dirname "$0")/.."

echo "Attente de PostgreSQL (db:5432)..."
for i in $(seq 1 60); do
  if python - <<'PY'
import socket, sys
try:
    socket.create_connection(("db", 5432), timeout=2).close()
except OSError:
    sys.exit(1)
PY
  then
    break
  fi
  sleep 2
done

pip install -e ".[dev]"
(cd frontend && npm ci)
alembic upgrade head
python scripts/bootstrap.py --demo
echo "Installation terminée."
