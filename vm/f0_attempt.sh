#!/bin/bash
# One scheduled attempt, non-interactive, on VM-O. Usage: f0_attempt.sh TRIAL_ID
#   (F0-nnn Claude Code, F0C-nnn Codex, Q05/Q05C/Q09R gates, P-nnn pilot with the integration taken from the row)
# Same steps as the manual procedure: schedule hash check, row from the schedule file, run_trial.sh, summary,
# then the frozen stop rule. Exit 0 = attempt valid, continue; exit 10 = apparatus stop condition, halt the series;
# exit 11 = schedule check failed (nothing run). Agent outcomes never cause a stop.
set -uo pipefail
T=$1; S=/srv/f0; PY=$S/venv/bin/python
source ~/f0.env
# Series settings, fixed before each series (seed = first 8 hex of that series' frozen main commit)
case "$T" in
  F0C-*) SCH=$S/exports/F0C-schedule/schedule.json; SEED=$(( 16#b66b9d83 ))
         SCHED_SHA=d7f22f55d08112b47737d917e5b27de19f7557ceebff379024abb18b5deeac12
         SARGS="--prefix F0C --integration codex"; export F0_WORKFLOW=codex-maintenance.yml
         # Frozen oracle, scorer, stop rule and trial procedure (amendment F0-AM04, frozen before F0C-001);
         # the exact F0C files are archived under docs/frozen/F0C since the procedure moved on for Q05
         (cd $S/kit/docs/frozen/F0C && sha256sum -c --quiet ../../FREEZE_F0C.sha256) || { echo "FREEZE_MISMATCH"; exit 11; }
         echo "FREEZE_OK $(sha256sum < $S/kit/docs/FREEZE_F0C.sha256 | cut -c1-64)" ;;
  C-*)
         # Confirmatory (V3.1 s.10; freeze decisions D1-D7, approved 2026-12-14 05:05 CST): 200 runs in 25 blocks of 8;
         # integration per schedule row; attempt ceiling 220 including replacements; frozen by FREEZE_CONFIRMATORY
         SCH=$S/exports/C-schedule/schedule.json; SEED=$(( 16#b66b9d83 + 9 ))
         SCHED_SHA=c97d102c47fae9bda186bdcdbf39c2613894347c40459bf6df63d4938aed687c
         SARGS="--confirmatory"; export F0_FULL_APPARATUS=1
         N=$((10#${T#C-})); [ "$N" -ge 1 ] && [ "$N" -le 220 ] || { echo "ATTEMPT_CEILING $T (max C-220; amendment needed)"; exit 11; }
         (cd $S/kit/docs/frozen/CONFIRMATORY && sha256sum -c --quiet ../../FREEZE_CONFIRMATORY.sha256) || { echo "FREEZE_MISMATCH"; exit 11; }
         # live check: the installed kit files must be the frozen bytes (manifest paths mirror the kit layout)
         (cd $S/kit && sha256sum -c --quiet docs/FREEZE_CONFIRMATORY.sha256) || { echo "FREEZE_MISMATCH live_kit"; exit 11; }
         echo "FREEZE_OK $(sha256sum < $S/kit/docs/FREEZE_CONFIRMATORY.sha256 | cut -c1-64) live_kit_ok" ;;
  D-*)
         # Session-runner dry run (one block, before the confirmatory freeze; never pooled): checks the installed kit
         SCH=$S/exports/D-schedule/schedule.json; SEED=$(( 16#b66b9d83 + 11 ))
         SCHED_SHA=569286a0ca8bb790631cdeea96d434adb43f82c003ec0b1a208f020770364db5
         SARGS="--dryrun"; export F0_FULL_APPARATUS=1
         N=$((10#${T#D-})); [ "$N" -ge 1 ] && [ "$N" -le 8 ] || { echo "ATTEMPT_CEILING $T (max D-008)"; exit 11; }
         (cd $S/kit && sha256sum -c --quiet SHA256SUMS.txt) || { echo "FREEZE_MISMATCH"; exit 11; }
         echo "FREEZE_OK kit $(sha256sum < $S/kit/SHA256SUMS.txt | cut -c1-64)" ;;
  P-*)
         # Pilot (V3.1 s.10): 40 runs in 5 interleaved temporal blocks; integration per schedule row; ceiling 48
         SCH=$S/exports/P-schedule/schedule.json; SEED=$(( 16#b66b9d83 + 8 ))
         SCHED_SHA=8824b98c7c2ff12a3853edb7ea3779c83fdb55f0586ed590223e929aeecea3fb
         SARGS="--pilot --prefix P"; export F0_FULL_APPARATUS=1
         N=$((10#${T#P-})); [ "$N" -ge 1 ] && [ "$N" -le 48 ] || { echo "ATTEMPT_CEILING $T (max P-048; amendment needed)"; exit 11; }
         (cd $S/kit/docs/frozen/PILOT && sha256sum -c --quiet ../../FREEZE_PILOT.sha256) || { echo "FREEZE_MISMATCH"; exit 11; }
         echo "FREEZE_OK $(sha256sum < $S/kit/docs/FREEZE_PILOT.sha256 | cut -c1-64)" ;;
  Q09R-*)
         # Fresh confirmation of Q09 on real evidence for Claude Code under extract-0.2 (8 runs, 2 per scenario)
         SCH=$S/exports/Q09R-schedule/schedule.json; SEED=$(( 16#b66b9d83 + 7 ))
         SCHED_SHA=983e77a5269d578a6afe6bf457d9ef61daaf7ed4c2d8d6438ecb955b4d83c345
         SARGS="--q05 --n 8 --prefix Q09R --integration claude-code"; export F0_WORKFLOW=maintenance.yml
         export F0_FULL_APPARATUS=1
         (cd $S/kit/docs/frozen/Q09R && sha256sum -c --quiet ../../FREEZE_Q09R.sha256) || { echo "FREEZE_MISMATCH"; exit 11; }
         echo "FREEZE_OK $(sha256sum < $S/kit/docs/FREEZE_Q09R.sha256 | cut -c1-64)" ;;
  Q05C-*|Q05-*)
         # Gate Q05: ten consecutive engineering runs per integration on the full apparatus (GC, runtime state);
         # the Q05-frozen files are archived under docs/frozen/Q05 (extract-0.2 followed)
         if [ "${T#Q05C-}" != "$T" ]; then
           SCH=$S/exports/Q05C-schedule/schedule.json; SEED=$(( 16#b66b9d83 + 6 ))
           SCHED_SHA=eb2b98e4228f27ac0ada9a86cd4e8bf611cd5af27fb1e1d238c3a22c643f13b8
           SARGS="--q05 --prefix Q05C --integration codex"; export F0_WORKFLOW=codex-maintenance.yml
         else
           SCH=$S/exports/Q05-schedule/schedule.json; SEED=$(( 16#b66b9d83 + 5 ))
           SCHED_SHA=250fdb5a4848e654b9a385ae46922333406835fda873d5fcfef78d55fb0ae00a
           SARGS="--q05 --prefix Q05 --integration claude-code"; export F0_WORKFLOW=maintenance.yml
         fi
         export F0_FULL_APPARATUS=1
         (cd $S/kit/docs/frozen/Q05 && sha256sum -c --quiet ../../FREEZE_Q05.sha256) || { echo "FREEZE_MISMATCH"; exit 11; }
         echo "FREEZE_OK $(sha256sum < $S/kit/docs/FREEZE_Q05.sha256 | cut -c1-64)" ;;
  F0-*)  SCH=$S/exports/F0-schedule/schedule.json; SEED=$(( 16#a1ee6db7 ))
         SCHED_SHA=b7b8bd3e48a281008e311bfad2193e065b79eace2b3b9580773ed16fae8f0b66
         SARGS=""; export F0_WORKFLOW=maintenance.yml ;;
  *) echo "UNKNOWN_SERIES $T"; exit 11 ;;
esac
[ "$($PY $S/kit/tools/schedule.py --seed $SEED --per-scenario 3 $SARGS | sha256sum | cut -c1-64)" = "$SCHED_SHA" ] \
  && [ "$(sha256sum < $SCH | cut -c1-64)" = "$SCHED_SHA" ] || { echo "SCHEDULE_MISMATCH"; exit 11; }
read SC CB IG <<< "$(jq -r --arg t "$T" '.rows[] | select(.trial_id==$t) | "\(.scenario) \(.counterbalance) \(.integration // "")"' $SCH)"
# Replacement rule (pinned 2026-12-14, before any valid Q05 attempt): an attempt stopped by an apparatus fault is
# replaced by the next unused ID with the same scenario and counterbalance, recorded by vm/q05_replace.sh.
REP=$(dirname "$SCH")/replacements.jsonl
if [ -z "${SC:-}" ] && [ -f "$REP" ]; then
  ORIG=$(jq -r --arg t "$T" 'select(.trial_id==$t) | .replaces' "$REP" | head -1)
  [ -n "$ORIG" ] && read SC CB IG <<< "$(jq -r --arg t "$ORIG" '.rows[] | select(.trial_id==$t) | "\(.scenario) \(.counterbalance) \(.integration // "")"' $SCH)" \
    && echo "REPLACEMENT $T for $ORIG"
fi
[ -n "${SC:-}" ] || { echo "NOT_IN_SCHEDULE $T"; exit 11; }
# Mixed-integration series (pilot onwards): the schedule row names the integration, which picks the workflow
case "${IG:-}" in
  claude-code) export F0_WORKFLOW=maintenance.yml ;;
  codex)       export F0_WORKFLOW=codex-maintenance.yml ;;
esac
[ -e "$S/exports/$T" ] && { echo "ALREADY_RUN $T (IDs are never reused)"; exit 11; }
echo "SCHEDULE_OK $T $SC $CB ${IG:-}"
bash $S/kit/vm/run_trial.sh "$T" "$SC" "$CB" > ~/"${T}_console.txt" 2>&1; RC=$?
echo "run_trial exit $RC"
OUT=$(bash $S/kit/vm/f0_summary.sh "$T"); echo "$OUT"
# Frozen stop rule (apparatus conditions only), kept in its own file so it can be tested
REASONS=$(bash $S/kit/vm/f0_stoprule.sh "$RC" <<< "$OUT")
# Drift (pilot onwards): the model each provider reports must stay the one the series first reported for that
# integration; a change suspends the series (V3.1 s.3). Recorded per attempt in exports/<T>/model_reported.txt.
case "$T" in P-*|C-*|D-*)
  EVD=$S/evidence/$T
  if [ "${IG:-}" = "codex" ]; then
    M=$(cat $EVD/GI/codex_sessions/*/*/*/rollout-*.jsonl 2>/dev/null | jq -r 'select(.type=="turn_context") | .payload.model // empty' | sort -u | paste -sd, -)
  else
    M=$(jq -r '.model // empty' $EVD/GI/raw_bodies/*.response.json 2>/dev/null | sort -u | paste -sd, -)
  fi
  echo "${IG:-?} ${M:-unknown}" > $S/exports/$T/model_reported.txt; echo "model_reported ${IG:-?} ${M:-unknown}"
  if [ "${T#P-}" != "$T" ]; then
    FIRST=$(grep -h "^${IG:-?} " $(ls $S/exports/P-*/model_reported.txt 2>/dev/null | sort) 2>/dev/null | head -1 | cut -d' ' -f2-)
  else  # confirmatory and dry run: the models frozen from the pilot
    case "${IG:-}" in claude-code) FIRST=claude-sonnet-5-5 ;; codex) FIRST=gpt-6.2-sol ;; *) FIRST=frozen-model ;; esac
  fi
  [ -n "$FIRST" ] && [ "$FIRST" != "${M:-unknown}" ] && REASONS="$REASONS model_drift" ;;
esac
if [ -n "$REASONS" ]; then echo "ATTEMPT_STOP $T $REASONS"; exit 10; fi
echo "ATTEMPT_OK $T"
