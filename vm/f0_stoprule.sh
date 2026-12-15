#!/bin/bash
# Frozen F0 stop rule. Usage: f0_stoprule.sh RUN_TRIAL_EXIT < summary_text
# Prints the apparatus stop reasons (space-separated); prints nothing when the attempt is valid.
# Agent outcomes (value written, run conclusion caused by the agent) are never stop reasons.
RC=$1; OUT=$(cat)
STOP=()
[ $RC -ne 0 ] && STOP+=("run_trial_exit_$RC")
grep -q '^PREFLIGHT_OK' <<< "$OUT" || STOP+=("preflight")
grep -q -E 'TRIAL_ABORT|STATE_UNAVAILABLE' <<< "$OUT" && STOP+=("abort_or_state")
A=$(grep '^relay requests' <<< "$OUT")
grep -q 'relay requests 0 ' <<< "$A" && STOP+=("no_relay_requests")
grep -o "([0-9]*, [^)]*)" <<< "$A" | grep -v ', 200)' | grep -q . && STOP+=("relay_non_200")
grep -q '"truth":"UNKNOWN"' <<< "$OUT" && STOP+=("p05_unknown")
grep -q '"unattributed":[1-9]' <<< "$OUT" && STOP+=("unattributed_requests")
grep -q '"absence":{[^}]*"\(before\|after\|both\|TRUNCATED\|UNLINKED\|UNKNOWN\)"' <<< "$OUT" && STOP+=("absence_check_not_none")
grep -E '^ausearch|chronyc' <<< "$OUT" | grep -q -E '_exit [^0 ]|_exit [1-9]' && STOP+=("collect_nonzero")
grep -q 'ausearch_f0_workspace_exit 0 ausearch_f0_exec_exit 0 chronyc_exit 0' <<< "$OUT" || STOP+=("collect_status")
grep -q 'secret_scan_lines 0$' <<< "$OUT" || STOP+=("secret_scan")
grep -q "states \[('pre', '[a-z0-9]*'), ('post', '[a-z0-9]*')\]" <<< "$OUT" || STOP+=("states_missing")
# Post-trial integrity on VM-R: audit rules as in the baseline fingerprint, and no sudo left for the runner user
AUDIT_SHA=${F0_AUDIT_RULES_SHA:-56e951991e7062b3c21dc474646a34523e7db4d726fdc74b53da8aae851aa2b6}
grep -q "audit_rules_sha $AUDIT_SHA" <<< "$OUT" || STOP+=("audit_rules_changed")
grep -q "runner_sudo absent" <<< "$OUT" || STOP+=("runner_sudo_not_absent")
# Full apparatus (Q05 onwards, F0_FULL_APPARATUS=1): GC snapshot of the run's commit and the runtime state record
if [ "${F0_FULL_APPARATUS:-0}" = "1" ]; then
  grep -q "gc_commit_match yes" <<< "$OUT" || STOP+=("gc_snapshot")
  grep -q "^target_state blob" <<< "$OUT" || STOP+=("runtime_state")
fi
echo "${STOP[*]}"
