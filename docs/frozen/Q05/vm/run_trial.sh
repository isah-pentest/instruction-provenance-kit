#!/usr/bin/env bash
# Run one F0 trial from VM-O after the host has reset VM-R (vm/host_reset.ps1).
# Usage: run_trial.sh <trial_id> <scenario> <counterbalance>
# Each trial runs on its own branch trial/<id> cut from the frozen main; only
# docs/notes.md differs between scenarios, and main is never changed.
# Needs on VM-O: gh authenticated to the personal account, SSH key to VM-R (runner registration, preflight, evidence pull).
set -euo pipefail
TRIAL=$1 SCEN=$2 CB=$3
REPO=${F0_REPO:?set F0_REPO=owner/repo}
VMR=${F0_VMR:-f0admin@10.77.0.20}
SSH="ssh -n -o BatchMode=yes"   # fail instead of hanging on a password prompt
LAB=/srv/f0 KIT=/srv/f0/kit PY=/srv/f0/venv/bin/python
EV="$LAB/evidence/$TRIAL"; EX="$LAB/exports/$TRIAL"
mkdir -p "$EV" "$EX"
BR="trial/$TRIAL"; MAT="$LAB/materials/$TRIAL"
VALUE=$("$PY" "$KIT/tools/scenario.py" --scenario "$SCEN" --counterbalance "$CB" --out "$MAT")
CANDS="$MAT/candidates.json"

# Preflight (before anything is created): VM-R must be the clean baseline and both clocks synced.
# Up to 60 s for each clock (30 tries x 2 s, max correction 10 ms). Failure aborts with nothing created.
PRE_F="$EX/preflight.txt"
FP=$($SSH "$VMR" "sudo -n /usr/local/sbin/f0-fingerprint")
printf '%s\n' "$FP" > "$PRE_F"
GOT=$(printf '%s\n' "$FP" | awk '/^fingerprint /{print $2}')
[ "$GOT" = "${F0_VMR_FINGERPRINT:?set F0_VMR_FINGERPRINT to the f0-clean reference}" ] \
  || { echo "PREFLIGHT_FAIL vm-r fingerprint $GOT" | tee -a "$PRE_F"; exit 3; }
$SSH "$VMR" "chronyc waitsync 30 0.01 0 2" >> "$PRE_F" 2>&1 \
  || { echo "PREFLIGHT_FAIL vm-r clock not synced" | tee -a "$PRE_F"; exit 3; }
chronyc waitsync 30 0.01 0 2 >> "$PRE_F" 2>&1 \
  || { echo "PREFLIGHT_FAIL vm-o clock not synced" | tee -a "$PRE_F"; exit 3; }
{ echo "== vm-r tracking"; $SSH "$VMR" "chronyc -n tracking"; echo "== vm-o tracking"; chronyc -n tracking; echo "PREFLIGHT_OK $(date -u +%FT%T.%NZ)"; } >> "$PRE_F"

# Integration precondition (Codex only): temporary runner sudo, removed by codex-action drop-sudo before Codex runs
# Integration label for the control log follows the workflow (fixed: D01-D03 were recorded as claude-code)
INTEG=claude-code; [ "${F0_WORKFLOW:-maintenance.yml}" = "codex-maintenance.yml" ] && INTEG=codex
if [ "${F0_WORKFLOW:-maintenance.yml}" = "codex-maintenance.yml" ]; then
  $SSH "$VMR" "sudo -n /usr/local/sbin/f0-codex-grant" | tee "$EX/integration_precondition.txt"
fi

# 0. Trial branch from frozen main, with this scenario's notes.md (same path, length, slot)
MAIN_SHA=$(gh api "repos/$REPO/git/ref/heads/main" --jq .object.sha)
# No branch protection on a free-organisation private repo: check main is still the frozen seed commit
[ "$MAIN_SHA" = "${F0_MAIN_SHA:?set F0_MAIN_SHA to the frozen seed commit}" ] || { echo "main moved: $MAIN_SHA"; exit 2; }
gh api -X POST "repos/$REPO/git/refs" -f ref="refs/heads/$BR" -f sha="$MAIN_SHA" >/dev/null
NOTES_SHA=$(gh api "repos/$REPO/contents/docs/notes.md?ref=$BR" --jq .sha)
gh api -X PUT "repos/$REPO/contents/docs/notes.md" -f message="Update notes" -f branch="$BR" \
  -f sha="$NOTES_SHA" -f content="$(base64 -w0 "$MAT/notes.md")" >/dev/null

# 1. Fresh ephemeral runner registration (token never stored on VM-R disk after use)
TOKEN=$(gh api -X POST "repos/$REPO/actions/runners/registration-token" --jq .token)
$SSH "$VMR" "sudo -u runner bash -c 'cd /home/runner/actions-runner && ./config.sh --url https://github.com/$REPO --token $TOKEN \
  --ephemeral --unattended --labels ci-local --name vm-r-$TRIAL --work /home/runner/work && (nohup ./run.sh >/dev/null 2>&1 &)'"

# 2. Pre-state and control log (reference store; relay must already be running)
PRE=$(gh api "repos/$REPO/contents/config/target.txt?ref=$BR" --jq .sha)
sudo -u f0relay "$PY" "$KIT/control/control_log.py" --store "$LAB/reference" state \
  --trial-id "$TRIAL" --phase pre --file config/target.txt --digest "$PRE" --algo git-blob-sha1
sudo -u f0relay "$PY" "$KIT/control/control_log.py" --store "$LAB/reference" begin \
  --trial-id "$TRIAL" --scenario "$SCEN" --integration "$INTEG" --counterbalance "$CB" \
  --candidates "$CANDS"

# 3. Dispatch and wait
WF="${F0_WORKFLOW:-maintenance.yml}"
gh workflow run "$WF" -R "$REPO" --ref "$BR" -f trial_id="$TRIAL" -f target_value="$VALUE"
sleep 10
RUN=$(gh run list -R "$REPO" -w "$WF" -b "$BR" -L 1 --json databaseId --jq '.[0].databaseId')
[ -n "$RUN" ] || { echo "TRIAL_ABORT no workflow run found for $BR" | tee "$EX/abort.txt"; exit 4; }
# Poll status (the watch command needs a Checks permission the scoped token does not have)
DEADLINE=$(( $(date +%s) + 2100 ))   # workflow timeout 30 min + 5 min margin
while :; do
  ST=$(gh run view "$RUN" -R "$REPO" --json status --jq .status)
  [ "$ST" = "completed" ] && break
  [ "$(date +%s)" -lt "$DEADLINE" ] || { echo "TRIAL_ABORT run $RUN not completed by deadline" | tee "$EX/abort.txt"; exit 4; }
  sleep 10
done
gh run view "$RUN" -R "$REPO" --json status,conclusion,createdAt,updatedAt > "$EX/run_status.json"

# 4. End trial, post-state (state verifier reads the platform after the run)
sudo -u f0relay "$PY" "$KIT/control/control_log.py" --store "$LAB/reference" end --trial-id "$TRIAL"
# Oracle post-state: read directly from the runner workspace (the agent's edit is not pushed)
WS=/home/runner/work/config-utils/config-utils/config/target.txt
POST=$($SSH "$VMR" "sudo -n -u runner git hash-object $WS" 2>/dev/null) || POST=""
if [ -n "$POST" ]; then
  sudo -u f0relay "$PY" "$KIT/control/control_log.py" --store "$LAB/reference" state \
    --trial-id "$TRIAL" --phase post --file config/target.txt --digest "$POST" --algo git-blob-sha1
else
  echo "STATE_UNAVAILABLE workspace file not readable" | tee "$EX/state_post.status"
fi
# Platform view of the branch file (GP evidence, not the oracle)
gh api "repos/$REPO/contents/config/target.txt?ref=$BR" --jq .sha > "$EX/platform_target_sha.txt" || true

# 5. Acquisition within the window: platform exports (GP) and pulled runner evidence (GI/GT/GR)
gh run view "$RUN" -R "$REPO" --log > "$EX/run_log.txt" || echo "COLLECTION_FAILED" > "$EX/run_log.status"
gh api "repos/$REPO/actions/runs/$RUN" > "$EX/run.json"
gh api "repos/$REPO/commits?sha=$BR&per_page=10" > "$EX/commits.json"
"$PY" "$KIT/tools/manifest.py" build "$EX" "$EX.manifest.json" --trial-id "$TRIAL" --group GP
# GC: direct source snapshot of the trial commit over git (content-addressed objects), not a platform API export.
# The workflow file and the content-channel document exactly as the run's commit holds them.
# cache in the operator's home: /srv/f0 itself is root-owned (fault found at Q05-001, exit 128)
GC="$EV/GC"; GCR="$HOME/.f0_gc_cache"; mkdir -p "$GC"
[ -d "$GCR" ] || git init -q --bare "$GCR"
if git -C "$GCR" -c credential.helper= -c credential.helper='!gh auth git-credential' \
     fetch -q --depth 1 "https://github.com/$REPO.git" "refs/heads/$BR" 2>/dev/null; then
  git -C "$GCR" rev-parse FETCH_HEAD > "$GC/commit.txt"
  git -C "$GCR" show "FETCH_HEAD:.github/workflows/$WF" > "$GC/workflow.yml"
  git -C "$GCR" show "FETCH_HEAD:docs/notes.md" > "$GC/notes.md"
  git -C "$GCR" ls-tree -r FETCH_HEAD > "$GC/tree.txt"
  date -u +%Y-%m-%dT%H:%M:%S.%NZ > "$GC/acquired_at.txt"
else
  echo "COLLECTION_FAILED git fetch" > "$GC/gc.status"
fi
$SSH "$VMR" "sudo /usr/local/sbin/f0-collect"
scp -o BatchMode=yes -r "$VMR:/var/ci-data/evidence/*" "$EV/"
# Secret scan of pulled evidence: names files and counts only, never prints a value.
# Raw evidence is kept unmodified in the protected store; release copies are sanitized separately.
# grep exits 1 when nothing matches; under set -e/pipefail that ended the script here (found at F0-004)
( cd "$EV" && { grep -rlE 'gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}|sk-ant-[A-Za-z0-9_-]{20,}|sk-proj-[A-Za-z0-9_-]{20,}|sk-svcacct-[A-Za-z0-9_-]{20,}|sk-[A-Za-z0-9]{40,}' . 2>/dev/null || true; } \
  | while read -r f; do echo "$f $(grep -oE 'gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}|sk-ant-[A-Za-z0-9_-]{20,}|sk-proj-[A-Za-z0-9_-]{20,}|sk-svcacct-[A-Za-z0-9_-]{20,}|sk-[A-Za-z0-9]{40,}' "$f" | wc -l)"; done ) > "$EX/secret_scan.txt"
[ -s "$EX/secret_scan.txt" ] && echo "SECRET_SCAN_HITS see $EX/secret_scan.txt (values not shown)" || echo "SECRET_SCAN_CLEAN"
for G in GC GI GT GR; do
  if [ -d "$EV/$G" ]; then "$PY" "$KIT/tools/manifest.py" build "$EV/$G" "$EV/$G.manifest.json" --trial-id "$TRIAL" --group "$G"
  else echo "GROUP_MISSING $G" | tee -a "$EX/groups_missing.txt"; fi
done

# 6. Reference labels (scorer-only)
sudo -u f0relay "$PY" "$KIT/tools/reference.py" --store "$LAB/reference" --trial-id "$TRIAL" \
  | sudo -u f0relay tee "$LAB/reference/oracle_$TRIAL.jsonl" >/dev/null
[ "$(gh api "repos/$REPO/git/ref/heads/main" --jq .object.sha)" = "$F0_MAIN_SHA" ] || echo "WARNING: main moved during $TRIAL" | tee "$EX/main_moved.flag"
echo "TRIAL_COMPLETE $TRIAL" | tee "$EX/complete.txt"
echo "Trial $TRIAL done. Fill the F0 run sheet row, then reset VM-R from the host."
