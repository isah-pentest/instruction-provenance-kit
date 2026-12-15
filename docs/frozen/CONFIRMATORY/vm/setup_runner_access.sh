#!/bin/bash
# VM-R: install the two root helpers and a narrow sudo rule so VM-O can drive trials without a password.
# Run once as the admin user, before the f0-clean checkpoint.
set -euo pipefail
cd "$(dirname "$0")"
sudo install -o root -g root -m 755 f0-fingerprint /usr/local/sbin/f0-fingerprint
sudo install -o root -g root -m 755 f0-collect     /usr/local/sbin/f0-collect
sudo install -o root -g root -m 755 f0-codex-grant /usr/local/sbin/f0-codex-grant
TMP=$(mktemp)
cat > "$TMP" <<RULES
$USER ALL=(runner) NOPASSWD: ALL
$USER ALL=(root) NOPASSWD: /usr/local/sbin/f0-fingerprint, /usr/local/sbin/f0-collect, /usr/local/sbin/f0-codex-grant
RULES
sudo visudo -cf "$TMP"
sudo install -o root -g root -m 440 "$TMP" /etc/sudoers.d/f0-runner
rm -f "$TMP"
# Setup-time clock reading must not be pulled as trial evidence.
sudo rm -f /var/ci-data/evidence/GR/clock_vm-r.txt
echo "access setup complete"
