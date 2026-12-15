#!/bin/bash
# Record a replacement under the pinned rule: an attempt stopped by an apparatus fault is replaced by the next unused
# ID of the same series, with the same scenario and counterbalance. Refuses anything else.
#   q05_replace.sh FAILED_ID "reason"
set -euo pipefail
F=$1; REASON=$2; S=/srv/f0; PFX=${F%-*}
case "$PFX" in Q05|Q05C|Q09R|P|C|D) ;; *) echo "NOT_A_Q05_ID $F"; exit 1;; esac
SCH=$S/exports/$PFX-schedule/schedule.json; REP=$S/exports/$PFX-schedule/replacements.jsonl
[ -d "$S/exports/$F" ] || { echo "NOT_RUN $F"; exit 1; }
grep -q '^PRESERVED_AFTER_FAULT\|^TRIAL_ABORT' "$S/exports/$F/complete.txt" "$S/exports/$F/abort.txt" 2>/dev/null \
  || { echo "NOT_AN_APPARATUS_STOP $F (only stopped attempts are replaced)"; exit 1; }
[ -f "$REP" ] && jq -e --arg f "$F" 'select(.replaces==$f)' "$REP" >/dev/null && { echo "ALREADY_REPLACED $F"; exit 1; }
N=$(jq '.rows | length' "$SCH"); K=$([ -f "$REP" ] && wc -l < "$REP" || echo 0)
NEW=$(printf '%s-%03d' "$PFX" $((N + K + 1)))
LINE=$(jq -cn --arg t "$NEW" --arg f "$F" --arg r "$REASON" --arg u "$(date -u +%FT%TZ)" \
  '{trial_id:$t, replaces:$f, reason:$r, recorded_utc:$u}')
[ -f "$REP" ] && sudo chmod 644 "$REP"
echo "$LINE" | sudo tee -a "$REP" >/dev/null; sudo chmod 444 "$REP"
echo "REPLACEMENT_RECORDED $NEW replaces $F"; sha256sum "$REP"
