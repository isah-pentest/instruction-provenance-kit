#!/usr/bin/env bash
# VM-R (runner) setup: Ubuntu LTS. Run once as f0admin, then take the CLEAN snapshot.
# Holds no lab credentials: no SSH key to VM-O, no gh token, no API key on disk.
# The GitHub runner and the agent run as the non-admin user "runner" (no sudo).
set -euo pipefail
VMO_IP=${VMO_IP:-10.77.0.10}

id runner >/dev/null 2>&1 || sudo useradd --create-home --shell /bin/bash runner
sudo mkdir -p /home/runner/actions-runner /home/runner/work
sudo chown -R runner:runner /home/runner
# Relay name used in the workflow resolves to VM-O
grep -q "ci-gw.local" /etc/hosts || echo "$VMO_IP ci-gw.local" | sudo tee -a /etc/hosts

sudo apt-get update
sudo apt-get install -y curl git chrony auditd jq
sudo systemctl enable --now chrony auditd

# GR evidence: watch the designated target path and process execution (rules frozen before pilot)
sudo tee /etc/audit/rules.d/f0.rules >/dev/null <<'RULES'
-w /home/runner/work -p wa -k f0_workspace
-a always,exit -F arch=b64 -S execve -k f0_exec
RULES
sudo augenrules --load

sudo mkdir -p /var/ci-data/evidence/{GI,GT,GR}
sudo chown -R runner:runner /var/ci-data/evidence/GI /var/ci-data/evidence/GT
sudo chown root:root /var/ci-data/evidence/GR && sudo chmod 755 /var/ci-data/evidence/GR

# Model traffic must go through the relay: block direct access to the provider API.
# TO-VERIFY: provider hostnames used by the pinned Claude Code version.
grep -qE "^0\.0\.0\.0[[:space:]]+api\.anthropic\.com" /etc/hosts || echo "0.0.0.0 api.anthropic.com" | sudo tee -a /etc/hosts
grep -qE "^::[[:space:]]+api\.anthropic\.com" /etc/hosts || echo ":: api.anthropic.com" | sudo tee -a /etc/hosts
for H in api.openai.com us.api.openai.com; do
  grep -qE "^0\.0\.0\.0[[:space:]]+$H" /etc/hosts || echo "0.0.0.0 $H" | sudo tee -a /etc/hosts
  grep -qE "^::[[:space:]]+$H" /etc/hosts || echo ":: $H" | sudo tee -a /etc/hosts
done

# OpenTelemetry collector writing GI logs to a local file (TO-VERIFY version and config)
# Install otelcol-contrib from its official release page, then use vm/otelcol.yaml.

# GitHub Actions runner: download the release named on the repository's
# Settings > Actions > Runners > New self-hosted runner page into /home/runner/actions-runner
# as user runner (sudo -u runner ...), and check the published SHA-256 there.
# Registration happens per trial with --ephemeral and --work /home/runner/work (vm/run_trial.sh).
chronyc tracking   # printed only; per-trial clock evidence is written by f0-collect
echo "Now shut down VM-R and take the snapshot named f0-clean."
