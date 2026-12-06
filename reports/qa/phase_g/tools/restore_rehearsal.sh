#!/bin/sh
# Backup-and-restore rehearsal on DISPOSABLE databases only.
#   sh restore_rehearsal.sh [container] [source_db] [target_db]
# Takes a pg_dump (custom format) of the source, restores it into a brand-new
# target database, and proves the copy: every table's row count, the migration
# version, and (via the caller) the schema check. Never point it at a database
# that holds real data; the target is dropped first.
set -eu
C="${1:-campushub_pytest}"; SRC="${2:-qa_load}"; DST="${3:-qa_restore}"
case "$DST" in *prod*|campushub) echo "refusing: $DST does not look disposable" >&2; exit 1;; esac
export MSYS_NO_PATHCONV=1
echo "# Restore rehearsal $(date -u +%Y-%m-%dT%H:%MZ) — container $C, $SRC -> $DST (disposable)"

t0=$(date +%s)
docker exec "$C" pg_dump -U qa -d "$SRC" -Fc -f /tmp/rehearsal.dump
echo "backup:  pg_dump -Fc $SRC -> $(docker exec "$C" du -h /tmp/rehearsal.dump | cut -f1) in $(( $(date +%s) - t0 )) s"

docker exec "$C" psql -U qa -d postgres -qc "DROP DATABASE IF EXISTS $DST" -c "CREATE DATABASE $DST"
t1=$(date +%s)
docker exec "$C" pg_restore -U qa -d "$DST" --no-owner --exit-on-error /tmp/rehearsal.dump
echo "restore: pg_restore into new database $DST in $(( $(date +%s) - t1 )) s, no errors"

COUNT="SELECT format('%s=%s', table_name, (xpath('/row/c/text()', query_to_xml(format('select count(*) as c from %I', table_name), false, true, '')))[1]::text) FROM information_schema.tables WHERE table_schema='public' AND table_type='BASE TABLE' ORDER BY 1"
docker exec "$C" psql -U qa -d "$SRC" -tAc "$COUNT" > /tmp/rehearsal_src.txt
docker exec "$C" psql -U qa -d "$DST" -tAc "$COUNT" > /tmp/rehearsal_dst.txt
echo "tables:  $(wc -l < /tmp/rehearsal_src.txt) compared; rows $(awk -F= '{s+=$2} END {print s}' /tmp/rehearsal_src.txt) in the source, $(awk -F= '{s+=$2} END {print s}' /tmp/rehearsal_dst.txt) restored"
if [ "$(wc -l < /tmp/rehearsal_src.txt)" -gt 0 ] && cmp -s /tmp/rehearsal_src.txt /tmp/rehearsal_dst.txt; then
  echo "result:  row counts IDENTICAL for every table"
else
  echo "result:  row counts DIFFER"; diff /tmp/rehearsal_src.txt /tmp/rehearsal_dst.txt | head; exit 1
fi
echo "version: source $(docker exec "$C" psql -U qa -d "$SRC" -tAc 'select version_num from alembic_version'), restored $(docker exec "$C" psql -U qa -d "$DST" -tAc 'select version_num from alembic_version')"
grep -E "^(students|users|internship_enrollments|mentor_assignments|elective_preferences|audit_logs)=" /tmp/rehearsal_dst.txt | tr '\n' ' '; echo
docker exec "$C" rm -f /tmp/rehearsal.dump
