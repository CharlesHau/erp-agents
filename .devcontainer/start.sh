#!/usr/bin/env bash
# Démarrage du Codespace : API (port 8000) puis interface (port 5173), chacune en arrière-plan.
# Journaux : /tmp/api.log et /tmp/ui.log. Le mandataire Vite relaie /api/* vers l'API.
cd "$(dirname "$0")/.."

if ! (echo > /dev/tcp/127.0.0.1/8000) 2>/dev/null; then
  setsid nohup uvicorn app.main:app --host 0.0.0.0 --port 8000 > /tmp/api.log 2>&1 < /dev/null &
fi
if ! (echo > /dev/tcp/127.0.0.1/5173) 2>/dev/null; then
  (cd frontend && setsid nohup npm run dev > /tmp/ui.log 2>&1 < /dev/null &)
fi
exit 0
