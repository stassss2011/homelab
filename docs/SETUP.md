# Full Setup Guide

These steps assume a fresh Raspberry Pi running Raspberry Pi OS Lite (64-bit) and a cloud host on Ubuntu Server 22.04 LTS. Debian 12 is an equally good choice for the cloud machine if you prefer a leaner base; the playbooks use apt everywhere, so switching between Ubuntu/Debian is seamless.

## 1. Prepare the Control Machine
- Install Git, Python 3, and Ansible: `python3 -m pip install --user ansible`.
- Clone this repository and change into it:  
  ```bash
  git clone https://github.com/<your-account>/homelab-codex.git
  cd homelab-codex
  ```
- Install Ansible collections: `ansible-galaxy collection install -r infra/ansible/requirements.yml`.
- Copy the Renovate-friendly validation script output locally for quick checks: `bash scripts/validate.sh` (it will fail until hosts are reachable—this is only to confirm dependencies).

## 2. Raspberry Pi Bootstrap
- Flash Raspberry Pi OS Lite (64-bit) to your SD card and enable SSH.
- Apply the `1_rpi_setup/README.md` instructions (USB boot enable, Docker cgroup tweaks, fan config).
- Ensure the Pi has a static/reserved IP and passwordless sudo for the control user (default playbooks expect `ops`; adjust in `infra/ansible/inventory/hosts.yml` if you use another user).
- Optional: Create `/etc/hosts` entries for local Traefik routes during testing.

## 3. Cloud Server Bootstrap
- Install Ubuntu Server 22.04 LTS (or Debian 12). Keep the base minimal—OpenSSH and unattended upgrades are enough.
- Create the same control user (`ops`) with sudo privileges and SSH keys.
- Configure a static public DNS entry pointing `headscale.<your-domain>` to this host. Open:
  - TCP 22 (SSH), 80/443 (Traefik/Headscale), 3001 (Uptime Kuma), and UDP 3478 (Headscale DERP STUN).

## 4. Configure Secrets
- Generate a strong password for restic and run `ansible-vault edit infra/ansible/group_vars/vault.yml`, adding:
  ```yaml
  vault_restic_password: "<long random string>"
  ```
- Create an rclone config for OneDrive on your control machine (`rclone config`). Copy the resulting `[remote]` block into the same vault file as `vault_restic_rclone_config`.
- Obtain a reusable Headscale auth key once Headscale is running; for first deploy leave `vault_tailscale_auth_key` empty. After Headscale starts, create the key and update the vault.
- If any services require credentials (e.g., Watchtower Telegram), add them to `services/cloud/.env` later.

## 5. Tailor Host Variables
- Edit `infra/ansible/inventory/hosts.yml` with the correct hostnames/IPs.
- Adjust `infra/ansible/group_vars/cloud.yml` and `infra/ansible/group_vars/rpi.yml` if you need different directories, domains, or excluded backup paths.
- Copy environment examples where needed:
  ```bash
  cp services/cloud/.env.example services/cloud/.env
  # optionally edit values (domain, tokens, etc.)
  ```

## 6. First Deployment
- Run the validation script: `bash scripts/validate.sh`.
- Apply the playbook:
  ```bash
  cd infra/ansible
  ansible-playbook playbooks/site.yml
  ```
- After the run, log into Headscale (`docker exec headscale headscale users create homelab`) and generate the reusable auth key, then update `vault_tailscale_auth_key` and re-run the playbook with `--tags tailscale`.

## 7. Automate Ongoing Operations
- Install the Renovate GitHub App (or deploy the Renovate container) against this repository so dependency PRs are created automatically.
- Enable the included GitHub Actions workflows (they run automatically once merged). When `main` fails validation, a rollback PR is opened—review and merge it to revert.
- For continuous delivery, point your GitOps runner (e.g., Komodo or a cron job) at the repo and execute `ansible-playbook infra/ansible/playbooks/site.yml` after every successful `main` change.

## 8. Optional: Zero-Touch Bootstrapping
- **Cloud (OVHcloud)**: Upload `docs/bootstrap/cloud_ovh_postinstall.sh` to the provider’s post-install script field, replacing the repository URL and secret placeholders. The script installs dependencies, clones the repo, restores Ansible vault data, and runs the playbook automatically.
- **Raspberry Pi**: In Raspberry Pi Imager, use the cloud-init advanced option and paste `docs/bootstrap/rpi_cloud_init.yaml` (update SSH keys, vault placeholders, and repo URL). On first boot the Pi will install packages, clone the repo, and apply the playbook limited to the Pi host.
- For both scripts, swap the inline vault placeholders with secure secret retrieval: object storage, metadata service, or injecting encrypted content that only the bootstrap script can decrypt.

## 9. Ongoing OS Maintenance
- The Ansible `common` role enables unattended security updates on both hosts (daily package list refresh, security patches, weekly autoclean) and schedules safe automatic reboots at 03:30 when required.
- For a planned full patch window (e.g., monthly), run:
  ```bash
  ansible-playbook infra/ansible/playbooks/site.yml --tags maintenance
  ```
  This performs `apt full-upgrade` on every host and reboots only if `/var/run/reboot-required` is present.
- Always trigger a restic snapshot (automatic hourly) before running maintenance; after completion check `journalctl -u unattended-upgrades` or Ansible output to confirm success.

## Recommended OS Variants
- **Raspberry Pi**: Raspberry Pi OS Lite (64-bit) keeps GPU firmware up-to-date and matches community tooling. Ubuntu Server on Pi works, but some overlays and fan scripts require extra tweaks.
- **Cloud Host**: Ubuntu Server LTS gives you predictable security updates and broad package support. Debian 12 offers a leaner base with slower moving packages—choose it if you prefer fewer background services. Both share the same apt commands, so the playbooks do not need changes.
