#!/usr/bin/env bash
# AI-generated (OpenCode). Pull changes made directly on the dev host back into
# this repo (this machine). Code is rsynced back excluding .git, data, venv
# and node_modules; nothing is deleted locally.
#
# If you committed on the remote, the commits can also be fetched with:
#   git fetch remote && git merge remote/main
# (git remote add remote ssh://user@host/home/user/piled)
# Afterwards review with git status/diff and commit locally.
#
# Configure with PILED_REMOTE_HOST / PILED_REMOTE_USER / PILED_REMOTE_DIR.
set -euo pipefail

REMOTE_HOST="${PILED_REMOTE_HOST:?set PILED_REMOTE_HOST}"
REMOTE_USER="${PILED_REMOTE_USER:-$(whoami)}"
REMOTE_DIR="${PILED_REMOTE_DIR:-$HOME/piled}"

cd "$(dirname "$0")/.."

rsync -a \
  --exclude '.git/' \
  --exclude 'data/' \
  --exclude '.venv/' \
  --exclude 'frontend/node_modules/' \
  --exclude '__pycache__/' \
  --exclude '*.pyc' \
  --exclude '.pytest_cache/' \
  --exclude '.opencode/' \
  "${REMOTE_USER}@${REMOTE_HOST}:${REMOTE_DIR}/" ./

echo "Pulled changes from ${REMOTE_USER}@${REMOTE_HOST}:${REMOTE_DIR} into $(pwd)"
git status -sb
echo "Review with git diff, then commit locally to land the changes in this repo."
