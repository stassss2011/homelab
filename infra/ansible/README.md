# GitOps Ansible Playbooks

Run `ansible-playbook -i inventory/hosts.yml playbooks/site.yml` to converge both the Raspberry Pi and the cloud host. The playbook installs Docker, enrolls each machine into the self-hosted Tailscale network backed by Headscale, and applies the container stacks defined under `services/`.

## Preparation
- Install dependencies locally: `python3 -m pip install ansible` and `ansible-galaxy collection install -r requirements.yml`.
- Provide SSH reachability for every host in `inventory/hosts.yml`. Use control users with passwordless sudo.
- Populate secrets such as `vault_tailscale_auth_key` and adjust host variables in `group_vars/*` (encrypt secrets with Ansible Vault or your secret manager).
- Point a DNS record for `headscale_hostname` at the cloud server and open TCP 443, UDP 3478, and TCP 3001 (for Uptime Kuma).
- Copy `services/cloud/.env.example` to `.env` and fill in domain- and token-specific values before deploying the cloud stack (the file is synced to `/opt/gitops/cloud/.env`).

## Workflow
1. Update Markdown docs or Compose definitions in the repository.
2. Commit and push to the Git remote.
3. From your automation runner or laptop, run the playbook command above. The roles push the latest configuration, restart containers as needed, and guarantee idempotent state.

GitHub Actions run `scripts/validate.sh` on every PR and push to `main`. External GitOps runners (Komodo, cron, etc.) can watch the default branch and execute `ansible-playbook playbooks/site.yml` after CI passes. When the deploy validation workflow fails on `main`, a rollback PR is generated automatically so you can revert the offending commit quickly.

Use tags for targeted runs:
- `common`: baseline packages.
- `docker`: container runtime.
- `tailscale`: client enrolment on every node.
- `services`: docker compose applications.
- `headscale`: control plane on the cloud host.
- `backup`: restic + rclone snapshots to OneDrive.

## Headscale Bootstrap
- After the first converge, create a user: `docker exec headscale headscale users create homelab`.
- Issue a reusable auth key for Ansible: `docker exec headscale headscale preauthkeys create --reusable --expiration 48h --user homelab` and store it as `vault_tailscale_auth_key`.
- Approve incoming nodes with `docker exec headscale headscale nodes list` as they appear.

## Backups (Restic + OneDrive)
- Create or reuse an rclone configuration for OneDrive (`rclone config`) and capture the `[remote]` block output. Store it with `ansible-vault edit infra/ansible/group_vars/vault.yml` as `vault_restic_rclone_config`.
- Generate a strong repository password and save it in the same vault file as `vault_restic_password`.
- The playbook installs restic+rclone, syncs the config to `/etc/restic/`, and schedules an hourly backup via systemd. Adjust `restic_backup_paths`/`restic_backup_excludes` in `group_vars/*` to stay within the 250 GB rolling budget.
- Restic retention defaults to 48 hourly, 14 daily, 8 weekly, and 6 monthly snapshots. Tweak `restic_forget_args` in `group_vars/all.yml` if you need tighter bounds.
- Run `ansible-playbook playbooks/site.yml --tags backup` to apply just the backup stack after secrets change.
