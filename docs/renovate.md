# Dependency updates

[Renovate](../renovate.json) opens pull requests against `main` in
`stassss2011/homelab`. It checks Compose images, Ansible image pins,
GitHub Actions, [Python tools](../requirements-dev.txt) and
[Ansible collections](../ansible/requirements.yml). Automerge is disabled.

## Preview locally

Register a private GitHub App and install it on this repository only.
Follow the [GitHub App permissions guide](https://docs.renovatebot.com/modules/platform/github/#running-as-a-github-app).
Keep its PEM outside the checkout. Set `RENOVATE_APP_CLIENT_ID` and the
absolute `RENOVATE_APP_KEY_FILE` path in the private `.env`.

From the repository root, activate the [local environment](../README.md#local-checks)
and start Docker. The runner requests a repository token for each run.

```sh
RENOVATE_APP_CLIENT_ID="$(python -m dotenv -f .env get RENOVATE_APP_CLIENT_ID)" \
RENOVATE_APP_KEY_FILE="$(python -m dotenv -f .env get RENOVATE_APP_KEY_FILE)" \
python stacks/renovate/run-with-app.py --dry-run=full
```

## Schedule on the Pi

The timer is disabled by default. To enable it, set `homelab_renovate_enabled: true`
on the host in the [inventory](../ansible/inventories/production/cm4.yml).
Apply the same playbook after changing the job, credentials or schedule.

```sh
python hardware/cm4/playbook.py renovate
```

The timer runs daily at 04:00 Europe/Kyiv and catches up after a missed run.
On the Pi, inspect `journalctl -u homelab-renovate.service`. Review each pull
request before merging. Dockhand picks up edge and app changes from `main`.
Reapply Ansible for host changes, including the Dockhand image.
