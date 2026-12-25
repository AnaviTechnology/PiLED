#!/usr/bin/env bash
# AI-generated (OpenCode). One-time dev deployment of PiLED on any Linux host
# over SSH (e.g. a Raspberry Pi): repo copied to $PILED_REMOTE_DIR, venv with
# hardware extras, systemd unit "piled-dev" installed and started.
#
# Configure via environment:
#   PILED_REMOTE_HOST   SSH host (required)
#   PILED_REMOTE_USER   SSH user (default: current user)
#   PILED_REMOTE_DIR    target directory on the remote (default: $HOME/piled)
#   PILED_REMOTE_PASS   remote sudo password, read once (or ~/.piled-remote-pass)
#
# What it does:
#   * copies this repo (including .git, so remote-side commits can be fetched
#     back) plus the built frontend (frontend/dist) to $PILED_REMOTE_DIR
#   * installs build deps and creates a venv with "piled[hardware]" (editable)
#   * the only hardware-specific part, auto-detected on the remote: on a
#     Raspberry Pi 5 also install the "pi5" extra (PIO neopixel driver)
#   * installs the piled-dev systemd unit (paths substituted into
#     deploy/pileld-dev.service) and grants passwordless:
#       sudo systemctl (restart|start|stop|status|daemon-reload) piled-dev
#     (written to /etc/sudoers.d/piled-dev - remove that file to revoke)
#   * enables + starts the service and checks http://<host>:8080/api/health
#
# After the first run, SSH key auth is expected (ssh-copy-id), so that
# deploy/sync-to-remote.sh and deploy/sync-from-remote.sh work without passwords.
set -euo pipefail

REMOTE_HOST="${PILED_REMOTE_HOST:-}"
REMOTE_USER="${PILED_REMOTE_USER:-$(whoami)}"
REMOTE_DIR="${PILED_REMOTE_DIR:-$HOME/piled}"

if [ -z "$REMOTE_HOST" ]; then
  echo "Set PILED_REMOTE_HOST, e.g. PILED_REMOTE_HOST=192.168.5.108" >&2
  exit 1
fi

if [ -n "${PILED_REMOTE_PASS:-}" ]; then
  PASS="$PILED_REMOTE_PASS"
elif [ -f "$HOME/.piled-remote-pass" ]; then
  PASS="$(cat "$HOME/.piled-remote-pass")"
else
  echo "Set PILED_REMOTE_PASS or create ~/.piled-remote-pass (one line) with the remote sudo password" >&2
  exit 1
fi

cd "$(dirname "$0")/.."

ssh_run()  { ssh -o StrictHostKeyChecking=accept-new "${REMOTE_USER}@${REMOTE_HOST}" "$@"; }
sudo_run() { ssh -o StrictHostKeyChecking=accept-new "${REMOTE_USER}@${REMOTE_HOST}" "sudo -S $*" <<<"$PASS"; }

echo "==> Copying repo to ${REMOTE_USER}@${REMOTE_HOST}:${REMOTE_DIR} (including .git)"
rsync -a \
  --exclude 'data/' --exclude '.venv/' --exclude 'frontend/node_modules/' \
  --exclude '__pycache__/' --exclude '*.pyc' --exclude '.opencode/' \
  ./ "${REMOTE_USER}@${REMOTE_HOST}:${REMOTE_DIR}/"

if [ ! -d frontend/dist ]; then
  echo "==> Building frontend (needs node/npm on this machine)"
  (cd frontend && npm install && npm run build)
fi
rsync -a frontend/dist/ "${REMOTE_USER}@${REMOTE_HOST}:${REMOTE_DIR}/frontend/dist/"

echo "==> Installing build dependencies on the remote"
sudo_run apt-get update
sudo_run apt-get install -y python3-venv python3-dev gcc make linux-libc-dev
# software PWM for analog strips (packaged on Debian / Raspberry Pi OS only)
sudo_run apt-get install -y python3-gpiozero python3-lgpio || echo "    (gpiozero/lgpio not available: no software PWM)"

echo "==> Creating venv and installing piled[hardware] (editable)"
if ssh_run 'grep -q "Raspberry Pi 5" /proc/device-tree/model 2>/dev/null'; then
  echo "    (Raspberry Pi 5 detected -> including [pi5] extra)"
  EXTRAS='hardware,pi5'
else
  EXTRAS='hardware'
fi
ssh_run "cd ${REMOTE_DIR} \
    && python3 -m venv --system-site-packages .venv \
    && .venv/bin/pip install --upgrade pip \
    && .venv/bin/pip install -e '.[${EXTRAS}]'"

echo "==> Installing systemd unit piled-dev + sudoers rule"
rsync -a deploy/pileld-dev.service "${REMOTE_USER}@${REMOTE_HOST}:/tmp/pileld-dev.service"
sudo_run sed -i "s|__PILED_DIR__|${REMOTE_DIR}|g" /tmp/pileld-dev.service
sudo_run cp /tmp/pileld-dev.service /etc/systemd/system/piled-dev.service
SUDOERS_FILE="$(mktemp)"
printf '%s ALL=(ALL) NOPASSWD: /usr/bin/systemctl restart piled-dev, /usr/bin/systemctl start piled-dev, /usr/bin/systemctl stop piled-dev, /usr/bin/systemctl status piled-dev, /usr/bin/systemctl daemon-reload\n' \
  "$REMOTE_USER" > "$SUDOERS_FILE"
rsync -a "$SUDOERS_FILE" "${REMOTE_USER}@${REMOTE_HOST}:/tmp/piled-dev.sudoers"
rm -f "$SUDOERS_FILE"
sudo_run cp /tmp/piled-dev.sudoers /etc/sudoers.d/piled-dev
sudo_run chmod 440 /etc/sudoers.d/piled-dev
sudo_run visudo -cf /etc/sudoers.d/piled-dev
sudo_run rm -f /tmp/piled-dev.sudoers
sudo_run systemctl daemon-reload
sudo_run systemctl enable --now piled-dev

echo "==> Waiting for the API"
ok=""
for _ in $(seq 1 30); do
  if curl -sf "http://${REMOTE_HOST}:8080/api/health" >/dev/null; then ok=1; break; fi
  sleep 2
done
if [ -z "$ok" ]; then
  echo "health check failed; last logs:" >&2
  ssh_run 'journalctl -u piled-dev -n 50 --no-pager' >&2 || true
  exit 1
fi
curl -sf "http://${REMOTE_HOST}:8080/api/health"; echo

echo "==> Done. Web UI + API: http://${REMOTE_HOST}:8080 (default login admin/admin)"
echo "    Logs:         ssh ${REMOTE_USER}@${REMOTE_HOST} 'journalctl -u piled-dev -f'"
echo "    Push changes: ./deploy/sync-to-remote.sh"
echo "    Pull changes: ./deploy/sync-from-remote.sh"
