#!/bin/sh
# Spike and recovery against the ISOLATED API (never production).
# 20 steady users throughout; after 30 s, 200 more arrive within 5 s and stay
# 40 s. When they stop, measure how long until the portal answers again: the
# health check and a signed-in student dashboard each under 1 s, three checks
# in a row.
#   usage: TAG=off sh spike.sh
set -eu
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$HERE/../../../.."
PY="${CAMPUSHUB_PYTHON:-$ROOT/.venv/Scripts/python.exe}"
OUT="$HERE/../load"
TAG="${TAG:-run}"
BASE="${QA_BASE_URL:-http://127.0.0.1:8201/api/v1}"
export QA_PG_CONTAINER="${QA_PG_CONTAINER:-campushub_pytest}" QA_BASE_URL="$BASE" PYTHONIOENCODING=utf-8
case "$BASE" in *railway.app*|*vercel.app*) echo "refusing to target production" >&2; exit 1;; esac
mkdir -p "$OUT"

TOKEN=$(curl -s -X POST "$BASE/auth/login" -H 'content-type: application/json' \
  -d '{"email":"ananya.menon.911@campushub.example.com","password":"Campus@123"}' \
  | "$PY" -c "import sys,json; print(json.load(sys.stdin)['tokens']['access_token'])")

"$PY" "$HERE/proc_sampler.py" ${LOAD_CONTAINER:+--container "$LOAD_CONTAINER"} --seconds 230 \
  --out "$OUT/spike-$TAG.cpu.json" > "$OUT/spike-$TAG.cpu.txt" &
(cd "$ROOT/reports/qa/tools" && "$PY" loadtest.py --users 20 --duration 210 --ramp 10 \
  --label "spike-base-20-$TAG" --db qa_load --out "$OUT") > "$OUT/spike-base-20-$TAG.txt" 2>&1 &
sleep 30
(cd "$ROOT/reports/qa/tools" && "$PY" loadtest.py --users 200 --duration 40 --ramp 5 \
  --label "spike-200-$TAG" --db qa_load --out "$OUT") > "$OUT/spike-200-$TAG.txt" 2>&1

start=$(date +%s); good=0
while [ "$good" -lt 3 ]; do
  h=$(curl -s -o /dev/null -m 30 -w "%{time_total}" "$BASE/health" || echo 30)
  d=$(curl -s -o /dev/null -m 30 -w "%{time_total}" -H "Authorization: Bearer $TOKEN" "$BASE/dashboard/student" || echo 30)
  if "$PY" -c "import sys; sys.exit(0 if $h < 1 and $d < 1 else 1)"; then good=$((good + 1)); else good=0; fi
  [ $(( $(date +%s) - start )) -gt 600 ] && break
  sleep 1
done
echo "recovered $(( $(date +%s) - start ))s after spike clients stopped (health ${h}s, dashboard ${d}s)" > "$OUT/spike-recovery-$TAG.txt"
wait
cat "$OUT/spike-200-$TAG.txt" "$OUT/spike-base-20-$TAG.txt" | grep "VU="
cat "$OUT/spike-recovery-$TAG.txt" "$OUT/spike-$TAG.cpu.txt"
