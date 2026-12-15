#!/bin/bash
# VM-O: give the running relay its OpenAI upstream (relay f0-0.2). Restarts the relay between trials only.
set -euo pipefail
U=/etc/systemd/system/f0-relay.service
# The OpenAI project is US data-resident: the API refuses api.openai.com (401 incorrect_hostname) and requires
# us.api.openai.com. Set (or correct) the named upstream; idempotent.
if grep -q -- "--extra-upstream openai=" "$U"; then
  sudo sed -i -E 's#--extra-upstream openai=[^ ]+#--extra-upstream openai=https://us.api.openai.com#' "$U"
else
  sudo sed -i 's|--upstream https://api.anthropic.com|--upstream https://api.anthropic.com --extra-upstream openai=https://us.api.openai.com|' "$U"
fi
grep ExecStart "$U"
sudo systemctl daemon-reload && sudo systemctl restart f0-relay && sleep 3 && systemctl is-active f0-relay
sudo -n -u f0relay /srv/f0/venv/bin/python - <<'PY'
import sys; sys.path.insert(0, '/srv/f0/kit/tools')
from canon import read_chain, verify_chain
e = read_chain('/srv/f0/reference/relay_log.jsonl'); print('chain OK', verify_chain(e)[:16], 'entries', len(e))
s = [x for x in e if x['kind'] == 'relay_start'][-1]; print('last start', s.get('relay_version'), s.get('extra_upstreams'))
PY
