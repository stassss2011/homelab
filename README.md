# homelab

Full setup of my homelab automation and service stack.

## Structure
- `1_rpi_setup/` – Raspberry Pi bootstrap notes and firmware tweaks.
- `infra/ansible/` – GitOps playbooks for provisioning the Pi and cloud server.
- `services/` – Docker Compose definitions that the playbooks deploy per host.
- `docs/SETUP.md` – end-to-end setup guide for fresh Raspberry Pi and cloud installs.

## GitOps Deployment
1. Edit Compose files or documentation in this repo.
2. On your control machine install dependencies: `python3 -m pip install ansible` and `ansible-galaxy collection install -r infra/ansible/requirements.yml`.
3. Configure hosts and secrets in `infra/ansible/inventory/` and `infra/ansible/group_vars/`, then copy `services/cloud/.env.example` to `.env` and fill domain tokens for the cloud stack.
4. Run `cd infra/ansible && ansible-playbook playbooks/site.yml` to converge both machines (Docker, Tailscale, services, Headscale).

## Services
- Raspberry Pi: Mosquitto MQTT broker, Prometheus node-exporter, Jackett indexer, Torrserver streaming backend, and Speedtest Tracker for local ISP metrics.
- Cloud host: Reverse proxy (Traefik), automation helpers (Watchtower, Autoheal), observability and portals (Dozzle, Homepage, Uptime Kuma), productivity apps (Grocy, CyberChef, Stirling PDF, Jupyter), and operational tooling (Portainer) alongside Headscale.

Each service has its configuration under `services/cloud/<name>/` or `services/rpi/` and remains fully managed by the Ansible GitOps workflow.

## Backups
- Hourly restic snapshots from both hosts to OneDrive through rclone with rolling retention (48 hourly, 14 daily, 8 weekly, 6 monthly) sized to stay within ~250 GB. Configure secrets via Ansible Vault as described in `infra/ansible/README.md` and adjust include/exclude paths in `infra/ansible/group_vars/` if storage pressure changes.

## Automation
- Renovate (`renovate.json`) raises dependency update PRs each Monday before 05:00 Kyiv time.
- GitHub Actions validate Ansible syntax and both Compose stacks on pull requests and on every push to `main`.
- If a `main` push fails validation, an automated rollback PR is opened to revert the offending commit so you can restore services quickly after review.
- The `common` role enables unattended security updates on both hosts; run `ansible-playbook infra/ansible/playbooks/site.yml --tags maintenance` monthly to apply full upgrades and reboot if required.
