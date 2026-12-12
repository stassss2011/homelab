#!/bin/sh
set -eu

cd "$(dirname "$0")/.."

printf '%s\n' 'Linting configuration and workflows'
yamllint --strict .yamllint.yml .github ansible hardware scripts stacks tests
actionlint .github/workflows/*.y*ml
zizmor --offline --no-progress --persona auditor .github/workflows

printf '%s\n' 'Checking scripts and running unit tests'
ruff check ansible hardware scripts stacks tests
ruff format --check ansible hardware scripts stacks tests
find ansible hardware scripts stacks -type f -name '*.sh' -exec shellcheck {} +
shellcheck ansible/roles/cm4_backup/files/homelab-backup
node --check stacks/apps/media/media-setup.mjs
python -B -m unittest discover -s tests

printf '%s\n' 'Checking the production inventory and all playbooks'
export ANSIBLE_INVENTORY_ANY_UNPARSED_IS_FAILED=true
export ANSIBLE_INVENTORY="$PWD/ansible/inventories/production/cm4.yml"
ansible-inventory --list >/dev/null
ansible-playbook --syntax-check ansible/playbooks/*.yml
ansible-lint --offline --strict --profile production ansible scripts/render-templates.yml

printf '%s\n' 'Rendering configuration locally with dummy facts and no credentials'
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
RENDER_DIR="$work" ansible-playbook scripts/render-templates.yml -e ansible_connection=local \
  -e edge_services_acme_email=ops@example.invalid
yamllint --strict "$work"/*.yaml
shellcheck "$work/uplink-dispatcher"

printf '%s\n' 'Validating merged Compose configurations without starting services'
compose_config() {
  docker compose --env-file /dev/null -f "$1" config --format json > "$work/$2.json"
}
compose_config "$work/compose.yaml" dockhand
compose_config stacks/apps/compose.yaml apps
HOMELAB_EDGE_RUNTIME="$work/runtime.yaml" compose_config stacks/edge/compose.yaml edge
RENOVATE_TOKEN=validation-only compose_config stacks/renovate/compose.yaml renovate
python scripts/check-formats.py "$work"
