# Repository Guidelines

## Project Structure & Module Organization
Keep the repository navigable by mirroring the existing layout. The root `README.md` gives the homelab overview; hardware-specific procedures live in subdirectories such as `1_rpi_setup/`, which contains the step-by-step Raspberry Pi bootstrap (`boot_from_usb_ssd.md`) and the matching config artifacts (`cmdline.txt`, `config.txt`). Automation that touches multiple hosts belongs under `infra/` (currently `infra/ansible/` plus supporting Compose files in `services/`). Cloud-hosted containers live in `services/cloud/` (one folder per stack plus the aggregated `docker-compose.yml`), while Pi-specific services sit in `services/rpi/`. Add new platforms or workflows in their own numbered folders (`2_.../`) with a local `README.md` that anchors supporting files.

## Build, Test, and Development Commands
This project is documentation-first, so treat Markdown quality as the primary “build.” Run `npx markdownlint "**/*.md"` before opening a PR to catch heading depth, list spacing, and code fence issues. When you change Ansible or Compose assets under `infra/` or `services/`, run `bash scripts/validate.sh` locally (it performs the Ansible syntax check and both Compose configs). The same script runs in CI, so keeping it green avoids rollback PRs. Use `ansible-playbook infra/ansible/playbooks/site.yml --tags maintenance` when you intentionally roll out OS upgrades; don’t run this tag in PR validation.

## Coding Style & Naming Conventions
Write in concise, procedural Markdown with sentence-case headings and numbered lists for ordered steps. Indent nested bullet lists by four spaces to avoid rendering glitches. Use fenced code blocks tagged with the command language (` ```bash `, ` ```ini `) and prefer lowercase `snake_case` for new filenames to match existing assets. Keep lines under 100 characters so changes diff cleanly.

## Testing Guidelines
Every instruction must be reproducible on fresh hardware. Execute the documented commands on a test device (or a disposable VM) and record any prompts or reboots that appear. For services such as the fan controller, confirm `systemctl status` reports `active` after reboot and document troubleshooting notes inline. Call out prerequisites (e.g., network connectivity) so contributors can recreate the environment without guesswork.

## Commit & Pull Request Guidelines
Follow the conventional, lowercase prefixes present in history (`feat:`, `fix:`, `docs:`) and keep the subject under 60 characters. Use the body to summarize hardware state changes and reference the affected folder (e.g., `1_rpi_setup`). Pull requests should link related issues, include screenshots or command logs when the change alters behavior, and list manual validation steps (what hardware, which commands, observed result). Request review once lint passes and docs have been smoke-tested.

## Security & Configuration Tips
Never commit credentials, Wi-Fi details, or private keys—store them in `.env.local`-style files excluded from Git. Back up secrets for automation (e.g., `vault_tailscale_auth_key`, `vault_restic_password`, `vault_restic_rclone_config`) with Ansible Vault, not plain YAML. If a procedure needs secrets, describe how to provision them securely and redact placeholders (`<SSID>`, `<TOKEN>`). Review configs for device-specific values before merging to keep the repo portable.
