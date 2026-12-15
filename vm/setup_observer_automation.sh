#!/bin/bash
# VM-O: narrow password-free sudo so the attempt script runs unattended. Only the kit's Python and tee as f0relay
# (exactly what run_trial.sh and f0_summary.sh already run with a password).
set -euo pipefail
TMP=$(mktemp)
echo "$USER ALL=(f0relay) NOPASSWD: /srv/f0/venv/bin/python, /usr/bin/tee" > "$TMP"
sudo visudo -cf "$TMP"
sudo install -o root -g root -m 440 "$TMP" /etc/sudoers.d/f0-observer
rm -f "$TMP"; echo "observer automation sudo rule installed"
