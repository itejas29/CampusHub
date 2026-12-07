#!/bin/sh
# Ramp series against the ISOLATED API (127.0.0.1:8201, database qa_load).
# usage: sh run_series.sh "10 25 50 100" [duration] [ramp]
set -eu
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$HERE/../../../.."
PY="${CAMPUSHUB_PYTHON:-$ROOT/.venv/Scripts/python.exe}"
OUT="$HERE/../load"
export QA_PG_CONTAINER="${QA_PG_CONTAINER:-campushub_pytest}" QA_BASE_URL="${QA_BASE_URL:-http://127.0.0.1:8201/api/v1}" PYTHONIOENCODING=utf-8
DURATION="${2:-60}"; RAMP="${3:-10}"
mkdir -p "$OUT"
for N in $1; do
  LABEL="${PREFIX:-ramp}-$N"
  "$PY" "$HERE/proc_sampler.py" ${LOAD_CONTAINER:+--container "$LOAD_CONTAINER"} --seconds $((DURATION + ${RAMP%.*} + 5)) --out "$OUT/$LABEL.cpu.json" > "$OUT/$LABEL.cpu.txt" &
  (cd "$ROOT/reports/qa/tools" && "$PY" loadtest.py --users "$N" --duration "$DURATION" --ramp "$RAMP" --label "$LABEL" --db qa_load --out "$OUT")
  wait
  echo "          $(cat "$OUT/$LABEL.cpu.txt")"
  sleep 20
done
