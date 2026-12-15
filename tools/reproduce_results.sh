#!/bin/bash
# Reproduce Paper A results end to end from the retained evidence and compare every output with the pins in
# docs/results/C_RESULTS.sha256 (and docs/results/TABLES.sha256 once committed). Stops at the first mismatch.
# Read-only on evidence, the reference store and /srv/f0/results_C; writes only OUTDIR.
# Usage (VM-O, as f0admin, from anywhere):  bash /srv/f0/kit/tools/reproduce_results.sh [OUTDIR]
set -euo pipefail
K=$(cd "$(dirname "$0")/.." && pwd); S=/srv/f0; R=$S/results_C; SCH=$S/exports/C-schedule/schedule.json
PIN=$K/docs/results/C_RESULTS.sha256; TPIN=$K/docs/results/TABLES.sha256
O=${1:-$S/repro_C_$(date -u +%Y%m%dT%H%M%SZ)}
pin() { awk -v n="$1" '$2==n {print $1}' "$PIN"; }
same() {  # same FILE NAME: compare with the pin; an unpinned name is reported, not failed
  local got want; got=$(sha256sum < "$1" | cut -c1-64); want=$(pin "$2")
  if [ -z "$want" ]; then echo "UNPINNED  $2  $got"
  elif [ "$got" = "$want" ]; then echo "MATCH     $2"
  else echo "MISMATCH  $2  got $got  pinned $want"; exit 1; fi; }
cd "$K"
sha256sum -c docs/FREEZE_CONFIRMATORY.sha256 --quiet && echo "MATCH     freeze (FREEZE_CONFIRMATORY)"
sudo install -d -o "$(id -un)" -g "$(id -gn f0relay)" -m 750 "$O"
same "$R/registry_v2.json" registry_v2.json
same "$SCH" schedule.json
sudo find $S/evidence -path "$S/evidence/C-*" -type f -exec sha256sum {} + | sort -k2 > "$O/evidence_C.sha256"
same "$O/evidence_C.sha256" evidence_C.sha256
# The pre-scoring listing must be the pinned one; the live store must match it, except that the running relay may
# append heartbeats to relay_log.jsonl after the series (tools/check_reference_snapshot.py states the rule).
same "$R/reference.sha256" reference.sha256
sudo -u f0relay python3 tools/check_reference_snapshot.py --listing "$R/reference.sha256" --store $S/reference \
  --series C- && echo "MATCH     reference store (heartbeat appends only)"
REG=$R/registry_v2.json
mapfile -t TRIALS < <(seq -f "C-%03g" 1 200)
# Redirects are intentionally written by f0admin (owner of OUTDIR); f0relay only reads.
# shellcheck disable=SC2024
sudo -u f0relay python3 analysis/run_real.py --store $S/reference --lab $S --registry "$REG" \
  --trials "${TRIALS[@]}" > "$O/C_real.jsonl"
same "$O/C_real.jsonl" C_real.jsonl
# shellcheck disable=SC2024
sudo -u f0relay python3 analysis/pilot_report.py --lab $S --registry "$REG" --run-real "$O/C_real.jsonl" \
  --schedule "$SCH" > "$O/C_report.json"
same "$O/C_report.json" C_report.json
python3 analysis/confirm_analysis.py --run-real "$O/C_real.jsonl" --schedule "$SCH" \
  --report "$O/C_report.json" > "$O/confirm_analysis.json"
same "$O/confirm_analysis.json" confirm_analysis.json
# shellcheck disable=SC2024
sudo -u f0relay python3 analysis/exploratory.py --lab $S --registry "$REG" --run-real "$O/C_real.jsonl" \
  --schedule "$SCH" > "$O/C_exploratory.json"
same "$O/C_exploratory.json" C_exploratory.json
# FIG_PY: a Python with matplotlib (docs/results/requirements-figures.txt), e.g. FIG_PY=~/figenv/bin/python3
FIG_PY=${FIG_PY:-python3}; MODE=()
"$FIG_PY" -c "import matplotlib" 2>/dev/null || { MODE=(--tables-only); echo "NOTE      matplotlib missing: tables only"; }
"$FIG_PY" analysis/figures.py --results "$O" --schedule "$SCH" --pins "$PIN" --out "$O/figures" "${MODE[@]}"
grep -E '  (tab[^ ]+\.(csv|tex)|figures\.tex)$' "$O/figures/MANIFEST.sha256" > "$O/TABLES.sha256"
grep -E '  fig[^ ]+\.(pdf|png)$' "$O/figures/MANIFEST.sha256" > "$O/FIGURES.sha256" || true
FPIN=$K/docs/results/FIGURES.sha256
if [ -s "$O/FIGURES.sha256" ] && [ -f "$FPIN" ]; then
  if diff <(grep -v '^#' "$FPIN") "$O/FIGURES.sha256" >/dev/null; then echo "MATCH     figures (FIGURES.sha256)"
  else echo "NOTE      figure bytes differ from the pinned VM-O build (rendering environment); values are in the tables"; fi
fi
if [ -f "$TPIN" ]; then
  if diff <(grep -v '^#' "$TPIN") "$O/TABLES.sha256" >/dev/null; then echo "MATCH     tables (TABLES.sha256)"
  else echo "MISMATCH  tables"; diff <(grep -v '^#' "$TPIN") "$O/TABLES.sha256"; exit 1; fi
else echo "UNPINNED  tables: commit $O/TABLES.sha256 as docs/results/TABLES.sha256"; fi
echo "DONE      $O"
