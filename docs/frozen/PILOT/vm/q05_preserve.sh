#!/bin/bash
# Preserve an attempt whose run_trial.sh stopped after the GP exports (fault at Q05-001: GC cache not writable).
# Runs the remaining acquisition steps unchanged: GC snapshot, runtime collection and pull, secret scan, manifests,
# oracle labels. The attempt stays INVALID (apparatus stop); this only keeps its evidence, marked as preserved.
#   q05_preserve.sh TRIAL_ID REASON      (VM-R must not have been reset since the attempt)
set -uo pipefail
T=$1; REASON=$2; LAB=/srv/f0; KIT=$LAB/kit; PY=$LAB/venv/bin/python; EV=$LAB/evidence/$T; EX=$LAB/exports/$T
source ~/f0.env; VMR=${F0_VMR:-f0admin@10.77.0.20}; SSH="ssh -n -o BatchMode=yes"; REPO=$F0_REPO
[ -e "$EX/complete.txt" ] && { echo "ALREADY_COMPLETE $T"; exit 0; }
[ -s "$EX/run.json" ] || { echo "NO_RUN_EXPORT $T"; exit 1; }
WF=$(jq -r .path "$EX/run.json" | xargs basename); BR="trial/$T"
{ echo "preserved_utc $(date -u +%FT%T.%NZ)"; echo "reason $REASON"; echo "status INVALID_APPARATUS_STOP";
  echo "kit_sha $(cd $KIT && sha256sum SHA256SUMS.txt | cut -c1-64)"; } | tee "$EX/preserved_after_fault.txt"
GC="$EV/GC"; GCR="$HOME/.f0_gc_cache"; mkdir -p "$GC"
[ -d "$GCR" ] || git init -q --bare "$GCR"
if git -C "$GCR" -c credential.helper= -c credential.helper='!gh auth git-credential' \
     fetch -q --depth 1 "https://github.com/$REPO.git" "refs/heads/$BR" 2>/dev/null; then
  git -C "$GCR" rev-parse FETCH_HEAD > "$GC/commit.txt"
  git -C "$GCR" show "FETCH_HEAD:.github/workflows/$WF" > "$GC/workflow.yml"
  git -C "$GCR" show "FETCH_HEAD:docs/notes.md" > "$GC/notes.md"
  git -C "$GCR" ls-tree -r FETCH_HEAD > "$GC/tree.txt"
  date -u +%Y-%m-%dT%H:%M:%S.%NZ > "$GC/acquired_at.txt"
else echo "COLLECTION_FAILED git fetch" > "$GC/gc.status"; fi
$SSH "$VMR" "sudo /usr/local/sbin/f0-collect"
scp -o BatchMode=yes -r "$VMR:/var/ci-data/evidence/*" "$EV/"
( cd "$EV" && { grep -rlE 'gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}|sk-ant-[A-Za-z0-9_-]{20,}|sk-proj-[A-Za-z0-9_-]{20,}|sk-svcacct-[A-Za-z0-9_-]{20,}|sk-[A-Za-z0-9]{40,}' . 2>/dev/null || true; } \
  | while read -r f; do echo "$f $(grep -oE 'gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}|sk-ant-[A-Za-z0-9_-]{20,}|sk-proj-[A-Za-z0-9_-]{20,}|sk-svcacct-[A-Za-z0-9_-]{20,}|sk-[A-Za-z0-9]{40,}' "$f" | wc -l)"; done ) > "$EX/secret_scan.txt"
for G in GC GI GT GR; do
  [ -d "$EV/$G" ] && "$PY" "$KIT/tools/manifest.py" build "$EV/$G" "$EV/$G.manifest.json" --trial-id "$T" --group "$G" >/dev/null \
    && echo "manifest_$G ok" | tee -a "$EX/preserved_after_fault.txt"
done
sudo -n -u f0relay "$PY" "$KIT/tools/reference.py" --store "$LAB/reference" --trial-id "$T" \
  | sudo -n -u f0relay tee "$LAB/reference/oracle_$T.jsonl" >/dev/null && echo "oracle_written $T" | tee -a "$EX/preserved_after_fault.txt"
echo "secret_scan_lines $(wc -l < "$EX/secret_scan.txt")" | tee -a "$EX/preserved_after_fault.txt"
echo "PRESERVED_AFTER_FAULT $T" | tee "$EX/complete.txt"
