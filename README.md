# Homelab

A Raspberry Pi CM4 runs Docker services and a Home Assistant OS guest.
Technitium resolves local names and Traefik serves HTTPS on the trusted LAN.

[Install the CM4](hardware/cm4/README.md) ·
[Operate services](docs/services.md) ·
[Back up and restore](docs/backups.md) ·
[Manage dependency updates](docs/renovate.md)

## Where to change things

| Change | Source | How it reaches the Pi |
| --- | --- | --- |
| Host, network, domain, pinned fan package | [Production inventory](ansible/inventories/production/cm4.yml) | Run the relevant [playbook](ansible/playbooks/). |
| Host provisioning, guest, timers and generated files | [Ansible roles](ansible/roles/) | Apply the role through its playbook. |
| DNS and reverse proxy containers | [Edge stack](stacks/edge/compose.yaml) | Dockhand polls `main` every two minutes. |
| Dashboard and media apps | [Apps stack](stacks/apps/compose.yaml) | Dockhand polls `main` every two minutes. |
| Dependency update rules and job | [Renovate config](renovate.json) and [runner](stacks/renovate/) | Reapply the optional `renovate` playbook. |
| SSD image and first boot | [CM4 tools](hardware/cm4/) | Use only when provisioning hardware. |

**Merging stack changes to `main` can deploy them automatically.** If an app
needs a new host directory, credential or generated file, provision it before
merging the Compose change. Keep secrets and runtime data outside Git.

## Pull requests

Open a **draft** to keep work in review. When the repository owner opens a
ready PR from a branch in this repository targeting `main`, or marks a draft
ready, [CI](.github/workflows/validate.yml) validates it and runs the Docker
startup test. Passing PRs merge automatically as a single squash commit.
New commits restart the checks. PRs from forks, other authors and bots
such as Renovate require a manual merge.

## Local checks

Run from the repository root with Python 3.14, Node.js and the Docker Compose
v2 CLI available. Install the tools once and activate the environment in each
new shell.

```sh
python3.14 -m venv .venv
. .venv/bin/activate
python -m pip --isolated install --index-url https://pypi.org/simple -r requirements-dev.txt
ansible-galaxy collection install -r ansible/requirements.yml
sh scripts/validate-config.sh
```

The [validator](scripts/validate-config.sh) checks YAML, Ansible, generated
templates, Compose, Python, shell, JavaScript and GitHub Actions. It checks
image digests, proxy network names and router domains across stacks. It uses test
data and runs without a Pi, Docker daemon or private `.env`.
[CI](.github/workflows/validate.yml) also starts a disposable copy of the
apps. With a local Docker daemon, run that check separately.

```sh
sh scripts/check-apps-startup.sh
```

## Apply a host change

Activate the same environment and restore the [private settings](hardware/cm4/README.md#prepare-logins)
from 1Password. Inspect the target before deploying a reviewed revision.

```sh
python hardware/cm4/playbook.py site --list-hosts
```

Choose the smallest playbook covering the change. For example,
`python hardware/cm4/playbook.py infrastructure` configures Docker, the edge
services and Dockhand. [Site](ansible/playbooks/site.yml) also reconfigures
networking, HAOS and the Renovate timer. [Cooling](hardware/cm4/fan.md) and
[backups](docs/backups.md) have separate playbooks. Check the live routes
after deployment with `sh scripts/check-services.sh 192.168.0.3`.

## Adding services and hosts

- Put a new app and its assets in `stacks/apps/<service>/`, include its
  Compose file from the parent stack and add [discovery labels](docs/services.md#discover-services-from-compose).
  Extend the startup and route checks. Include persistent data in the
  [backup plan](docs/backups.md) and test a restore.
- Put reusable host behaviour and defaults in a role. Keep board settings
  in inventory and imaging instructions under `hardware/<board>/`. Add new
  configuration templates to the [local rendering check](scripts/render-templates.yml).
