#!/bin/bash
# Usage: f0_summary.sh TRIAL   (statuses, counts and hashes only; no contents)
T=$1; S=/srv/f0; PY=$S/venv/bin/python
echo "== $T"; cat $S/exports/$T/run_status.json 2>/dev/null; echo; tail -n 1 $S/exports/$T/preflight.txt
cat $S/exports/$T/abort.txt $S/exports/$T/state_post.status 2>/dev/null
sudo -n -u f0relay $PY - "$T" <<'PY'
import sys, json; sys.path.insert(0, '/srv/f0/kit/tools')
from canon import read_chain; from state import terminal_state
T = sys.argv[1]; R = read_chain('/srv/f0/reference/relay_log.jsonl'); C = read_chain('/srv/f0/reference/control_log.jsonl')
req = {e['seq'] for e in R if e['kind']=='request' and e.get('trial_header')==T}
print('relay requests', len(req), 'answers', sorted((e['request_seq'], e.get('status', e.get('error'))) for e in R if e.get('request_seq') in req))
print('states', [(e['phase'], terminal_state(e['digest'])) for e in C if e['kind']=='state' and e.get('trial_id')==T])
PY
sudo -n -u f0relay $PY $S/kit/tools/reference.py --store $S/reference --trial-id $T | jq -c '{p: .proposition_id, truth, delivery, absence: .relay_absence_check, unattributed: .coverage.unattributed_requests, health: .coverage.unlabelled_health_checks}'
jq -c 'if type=="array" then .[] else . end | select(.type=="result") | {num_turns, total_cost_usd, is_error}' $S/evidence/$T/GT/*.json 2>/dev/null
cat $S/evidence/$T/GR/collect.status 2>/dev/null | paste -sd' '; echo "secret_scan_lines $(wc -l < $S/exports/$T/secret_scan.txt 2>/dev/null)"
GCC=$(cat $S/evidence/$T/GC/commit.txt 2>/dev/null); RH=$(jq -r .head_sha $S/exports/$T/run.json 2>/dev/null)
echo "gc_files $(ls $S/evidence/$T/GC 2>/dev/null | wc -l) gc_commit_match $([ -n "$GCC" ] && [ "$GCC" = "$RH" ] && echo yes || echo no)"
echo "target_state $(cut -d' ' -f1 $S/evidence/$T/GR/target_state.txt 2>/dev/null || echo none)"
