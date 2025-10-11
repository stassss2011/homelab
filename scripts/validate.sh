#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
pushd "$ROOT_DIR" >/dev/null

log() {
  printf '[%s] %s\n' "$(date --iso-8601=seconds)" "$*"
}

ensure_command() {
  if ! command -v "$1" >/dev/null 2>&1; then
    log "Missing required command: $1"
    exit 1
  fi
}

ensure_command python3

if ! command -v ansible-playbook >/dev/null 2>&1; then
  log "Installing Ansible via pip"
  python3 -m pip install --user --upgrade pip
  python3 -m pip install --user ansible
  export PATH="$HOME/.local/bin:$PATH"
fi

ensure_command ansible-playbook
ensure_command ansible-galaxy

if docker compose version >/dev/null 2>&1; then
  COMPOSE_CMD=(docker compose)
elif command -v docker-compose >/dev/null 2>&1; then
  COMPOSE_CMD=(docker-compose)
else
  log "Docker Compose is required (install docker compose plugin or docker-compose)."
  exit 1
fi

log "Installing Ansible collections"
ansible-galaxy collection install -r infra/ansible/requirements.yml

log "Running Ansible syntax check"
ansible-playbook -i infra/ansible/inventory/hosts.yml --syntax-check infra/ansible/playbooks/site.yml

log "Validating cloud docker-compose stack"
"${COMPOSE_CMD[@]}" -f services/cloud/docker-compose.yml config >/dev/null

log "Validating Raspberry Pi docker-compose stack"
"${COMPOSE_CMD[@]}" -f services/rpi/docker-compose.yml config >/dev/null

log "Validation completed successfully"
popd >/dev/null
