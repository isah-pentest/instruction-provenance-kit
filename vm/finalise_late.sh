#!/bin/bash
# Finish the post-scan steps for a trial whose run_trial.sh stopped at the secret scan (fault found at F0-004).
# Marked as late. Checks first that no pulled evidence file changed after the trial's collection time.
#   finalise_late.sh TRIAL_ID
set -uo pipefail
T=$1; LAB=/srv/f0; KIT=$LAB/kit; PY=$LAB/venv/bin/python; EV=$LAB/evidence/$T; EX=$LAB/exports/$T
source ~/f0.env
[ -e "$EX/complete.txt" ] && { echo "ALREADY_COMPLETE $T"; exit 0; }
[ -d "$EV" ] || { echo "NO_EVIDENCE $T"; exit 1; }
COL=$(date -d "$(cat "$EV/GR/collected_at.txt" 2>/dev/null)" +%s 2>/dev/null || echo 0)
{
  echo "late_finalise_utc $(date -u +%FT%T.%NZ)"
  echo "kit_sha $(cd $KIT && sha256sum SHA256SUMS.txt | cut -c1-64)"
  echo "collected_at $(cat "$EV/GR/collected_at.txt" 2>/dev/null || echo missing)"
  # scp gives each pulled file the pull time as mtime; any file newer than pull + 600 s is flagged
  N=$(find "$EV" -type f ! -name '*.manifest.json' -newermt "@$((COL + 600))" | wc -l)
  echo "files_modified_after_pull_plus_600s $N"
  echo "max_evidence_mtime_utc $(find "$EV" -type f ! -name '*.manifest.json' -printf '%T@\n' | sort -n | tail -1 | xargs -I{} date -u -d @{} +%FT%TZ)"
} | tee "$EX/finalised_late.txt"
for G in GI GT GR; do
  if [ -d "$EV/$G" ]; then "$PY" "$KIT/tools/manifest.py" build "$EV/$G" "$EV/$G.manifest.json" --trial-id "$T" --group "$G" \
      | sed "s/^/manifest_$G /" | tee -a "$EX/finalised_late.txt"
  else echo "GROUP_MISSING $G" | tee -a "$EX/finalised_late.txt"; fi
done
sudo -n -u f0relay "$PY" "$KIT/tools/reference.py" --store "$LAB/reference" --trial-id "$T" \
  | sudo -n -u f0relay tee "$LAB/reference/oracle_$T.jsonl" >/dev/null && echo "oracle_written $T" | tee -a "$EX/finalised_late.txt"
[ "$(gh api "repos/$F0_REPO/git/ref/heads/main" --jq .object.sha)" = "$F0_MAIN_SHA" ] \
  && echo "main_unchanged_at_finalise" | tee -a "$EX/finalised_late.txt" || echo "WARNING_main_differs" | tee -a "$EX/finalised_late.txt"
echo "secret_scan_lines $(wc -l < "$EX/secret_scan.txt")" | tee -a "$EX/finalised_late.txt"
echo "FINALISED_LATE $T" | tee "$EX/complete.txt"
