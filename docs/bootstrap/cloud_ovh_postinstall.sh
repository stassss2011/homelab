#!/bin/bash
# OVHcloud post-install bootstrap script
# Downloads the GitOps repository, installs requirements, restores secrets, and runs Ansible.
set -euo pipefail

REPO_URL="https://github.com/your-user/homelab-codex.git" # TODO: set to your repo
GIT_BRANCH="main"
WORKDIR="/opt/homelab"
VAULT_PASSWORD_FILE="/root/.ansible_vault_pass"
VAULT_CONTENT_FILE="/root/vault.yml" # Replace with a secure fetch if possible

log() {
  printf '[%s] %s\n' "$(date --iso-8601=seconds)" "$*"
}

log "Updating apt cache and installing base packages"
apt-get update
apt-get install -y git python3 python3-pip rclone restic

log "Installing Ansible via pip"
python3 -m pip install --upgrade pip
python3 -m pip install ansible

log "Preparing working directory"
mkdir -p "$WORKDIR"
cd "$WORKDIR"

if [ ! -d repo ]; then
  log "Cloning repository"
  git clone "$REPO_URL" repo
fi

cd repo
git fetch origin
git checkout "$GIT_BRANCH"
git pull --ff-only origin "$GIT_BRANCH"

log "Restoring vault password and secrets"
# WARNING: replace this example with a secure secret retrieval mechanism.
if [ -f "$VAULT_PASSWORD_FILE" ]; then
  cp "$VAULT_PASSWORD_FILE" infra/ansible/.vault_pass
else
  echo "SetYourVaultPasswordHere" > infra/ansible/.vault_pass
fi
chmod 600 infra/ansible/.vault_pass

if [ -f "$VAULT_CONTENT_FILE" ]; then
  cp "$VAULT_CONTENT_FILE" infra/ansible/group_vars/vault.yml
else
  cat <<'EOF' > infra/ansible/group_vars/vault.yml
$ANSIBLE_VAULT;1.1;AES256
# Replace with your encrypted vault data
EOF
fi

log "Installing Ansible collections"
ansible-galaxy collection install -r infra/ansible/requirements.yml

log "Running Ansible playbook"
cd infra/ansible
ANSIBLE_VAULT_PASSWORD_FILE=.vault_pass ansible-playbook playbooks/site.yml

log "Bootstrap completed"
