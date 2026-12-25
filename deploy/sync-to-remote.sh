#!/usr/bin/env bash
# AI-generated (OpenCode). Sync the working tree from this machine to the dev
# host over SSH and restart the piled-dev systemd service.
#
# .git, runtime data, venv and node_modules are NOT synced (the remote keeps
# its own .git; pull remote-side changes back with deploy/sync-from-remote.sh).
#
# Configure with PILED_REMOTE_HOST / PILED_REMOTE_USER / PILED_REMOTE_DIR.
# Requires SSH key auth to the remote and a sudoers rule allowing
# "sudo -n systemctl restart piled-dev" (installed by setup-remote-dev.sh).
set -euo pipefail

REMOTE_HOST="${PILED_REMOTE_HOST:?set PILED_REMOTE_HOST}"
REMOTE_USER="${PILED_REMOTE_USER:-$(whoami)}"
REMOTE_DIR="${PILED_REMOTE_DIR:-$HOME/piled}"

cd "$(dirname "$0")/.."

# frontend/dist is git-ignored but needed on the remote; build it if missing.
if [ ! -d frontend/dist ]; then
  echo "frontend/dist missing - building frontend (needs node/npm)..."
  (cd frontend && npm install && npm run build)
fi

rsync -a --delete \
  --exclude '.git/' \
  --exclude 'data/' \
  --exclude '.venv/' \
  --exclude 'frontend/node_modules/' \
  --exclude '__pycache__/' \
  --exclude '*.pyc' \
  --exclude '.pytest_cache/' \
  --exclude '.opencode/' \
  ./ "${REMOTE_USER}@${REMOTE_HOST}:${REMOTE_DIR}/"

# pick up new Python dependencies (the venv install is editable)
ssh "${REMOTE_USER}@${REMOTE_HOST}" "cd ${REMOTE_DIR} && .venv/bin/pip install -q -e ."

ssh "${REMOTE_USER}@${REMOTE_HOST}" 'sudo -n systemctl restart piled-dev'
echo "Synced to ${REMOTE_USER}@${REMOTE_HOST}:${REMOTE_DIR} and restarted piled-dev"
echo "Logs: ssh ${REMOTE_USER}@${REMOTE_HOST} 'journalctl -u piled-dev -f'"
