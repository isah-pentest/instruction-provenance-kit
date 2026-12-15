#!/usr/bin/env bash
# VM-O (observer) setup: Ubuntu LTS. Run once as an admin user, then snapshot VM-O.
# Holds the boundary relay, the protected reference store and the exporters.
set -euo pipefail

LAB=/srv/f0
sudo apt-get update
sudo apt-get install -y python3 python3-venv git chrony jq openssh-client
# gh CLI: install from GitHub's apt repository (see cli.github.com); TO-VERIFY current instructions

sudo useradd --system --create-home --shell /usr/sbin/nologin f0relay || true
sudo mkdir -p "$LAB"/{reference,evidence,exports,kit}
sudo install -d -o "$USER" -g "$USER" -m 755 "$LAB/materials"
sudo chown -R f0relay:f0relay "$LAB/reference"
# operator-owned working folders (run_trial.sh runs as this admin user)
sudo chown -R "$USER":"$USER" "$LAB/evidence" "$LAB/exports"
sudo chmod 700 "$LAB/reference"          # scorer-only store; evaluator account gets no access

# venv is root-owned and read-only for the relay user
[ -x "$LAB/venv/bin/python" ] || sudo python3 -m venv "$LAB/venv"
sudo "$LAB/venv/bin/pip" install --quiet aiohttp==3.14.5 pytest pyyaml
"$LAB/venv/bin/python" -c "import aiohttp, yaml; print('venv ok, aiohttp', aiohttp.__version__)"

sudo systemctl enable --now chrony
chronyc tracking | tee "$LAB/exports/clock_vm-o.txt"

cat <<'UNIT' | sudo tee /etc/systemd/system/f0-relay.service
[Unit]
Description=F0 boundary relay
After=network-online.target
[Service]
User=f0relay
ExecStart=/srv/f0/venv/bin/python /srv/f0/kit/relay/boundary_relay.py --store /srv/f0/reference --port 8787 --upstream https://api.anthropic.com --extra-upstream openai=https://us.api.openai.com
Restart=no
[Install]
WantedBy=multi-user.target
UNIT
sudo systemctl daemon-reload
echo "Copy the kit to $LAB/kit, run its tests, then: sudo systemctl start f0-relay"
VMR_IP=${VMR_IP:-10.77.0.20}
sudo ufw allow OpenSSH
sudo ufw allow from "$VMR_IP" to any port 8787 proto tcp
sudo ufw --force enable
sudo ufw status verbose | tee "$LAB/exports/ufw_vm-o.txt"
