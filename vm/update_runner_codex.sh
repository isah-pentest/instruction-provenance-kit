#!/bin/bash
# VM-R (once, before the shared checkpoint): block the OpenAI API host for IPv4 and IPv6, so Codex traffic can
# reach the provider only through the relay. Same rule already applied to api.anthropic.com.
set -euo pipefail
# codex-action drop-sudo needs setfacl (acl); the :workspace sandbox uses bubblewrap
sudo apt-get install -y acl bubblewrap >/dev/null && echo "packages: $(dpkg-query -W -f='${Package} ${Version}  ' acl bubblewrap)"
for H in api.openai.com us.api.openai.com; do
  grep -qE "^0\.0\.0\.0[[:space:]]+$H" /etc/hosts || echo "0.0.0.0 $H" | sudo tee -a /etc/hosts
  grep -qE "^::[[:space:]]+$H" /etc/hosts || echo ":: $H" | sudo tee -a /etc/hosts
done
grep -E "anthropic|openai|ci-gw" /etc/hosts
for H in api.openai.com us.api.openai.com; do
  echo "$H -> $(getent ahosts $H | awk '{print $1}' | sort -u | paste -sd' ')"
  curl -sS -m 5 -o /dev/null https://$H && echo "REACHABLE $H" || echo "BLOCKED $H"
done
