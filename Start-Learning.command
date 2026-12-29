#!/bin/bash
# Local synthetic learning workspace. Launch after following the README setup.
set -eu
cd "$(dirname "$0")"
export PATH="/usr/local/bin:/opt/homebrew/bin:$PATH"
export TRAJECTDB_URL=http://127.0.0.1:18777 TRAJECTDB_API_KEY="" FUTURE_AGI_ENABLED=false GEMINI_API_KEY=""
export NEXT_PUBLIC_API_URL=http://127.0.0.1:8019 NEXT_TELEMETRY_DISABLED=1
export DATABASE_URL="sqlite:///$PWD/data/learning.db" UPLOAD_DIR="$PWD/data/learning-uploads"
py=backend/.venv/bin/python
if [ ! -x "$py" ]; then py=data/venv/bin/python; fi
[ -x "$py" ] && [ -x data/bin/trajectdb ] && [ -d omega/node_modules ] || {
  echo "Follow README setup first. Python, TrajectDB and Omega are required."; exit 1; }
# Persist only this isolated demo's signing key across local restarts.
umask 077
if [ ! -s data/learning.key ]; then
  "$py" -c 'import secrets; print(secrets.token_urlsafe(48))' > data/learning.key
fi
export APP_SECRET_KEY="$(cat data/learning.key)"
if curl -fsS http://127.0.0.1:8019/api/health >/dev/null 2>&1 && curl -fsS http://127.0.0.1:3001/ >/dev/null 2>&1; then
  echo "Learning demo is already running."
  if [ -t 1 ]; then open http://127.0.0.1:3001/; fi
  exit 0
fi
pids=()
cleanup() {
  for pid in "${pids[@]}"; do kill "$pid" 2>/dev/null || true; done
}
trap cleanup EXIT
trap 'exit 0' INT TERM
if ! curl -fsS "$TRAJECTDB_URL/api/v1/stats" >/dev/null 2>&1; then
  data/bin/trajectdb serve --data data/traject --bind 127.0.0.1:18777 --health-bind 127.0.0.1:18778 --workers 2 &
  pids+=($!)
fi
"$py" -B -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8019 &
pids+=($!)
if [ ! -f frontend/.next/BUILD_ID ] || ! grep -rlq '127.0.0.1:8019' frontend/.next/static/chunks; then
  npm run build --prefix frontend
fi
(cd frontend && exec node_modules/.bin/next start -p 3001 -H 127.0.0.1) &
pids+=($!)
for n in {1..40}; do
  if curl -fsS http://127.0.0.1:8019/api/health >/dev/null 2>&1 && curl -fsS http://127.0.0.1:3001/ >/dev/null 2>&1; then
    echo 'Open http://127.0.0.1:3001/ and choose Try the learning demo. Press Ctrl+C to stop.'
    if [ -t 1 ]; then open http://127.0.0.1:3001/; fi
    wait
    exit
  fi
  sleep 1
done
echo "Startup failed. Check the ports and setup above."
exit 1
