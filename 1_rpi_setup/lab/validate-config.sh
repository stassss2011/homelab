#!/bin/sh
set -eu

cd "$(dirname "$0")/../.."

printf '%s\n' 'Validating application Compose configuration'
docker compose -f stacks/apps/compose.yaml config --quiet
printf '%s\n' 'Validating edge Compose configuration'
edge_runtime=$(mktemp)
trap 'rm -f "$edge_runtime"' EXIT
printf '%s\n' 'services:' '  traefik: {}' '  technitium: {}' > "$edge_runtime"
HOMELAB_EDGE_RUNTIME="$edge_runtime" docker compose -f stacks/edge/compose.yaml config --quiet
printf '%s\n' 'Validating Renovate Compose configuration'
RENOVATE_TOKEN=validation-only docker compose -f stacks/renovate/compose.yaml config --quiet

cd 1_rpi_setup/ansible
for playbook in ./*.yml; do
  case $playbook in
    ./requirements.yml) continue ;;
    ./fan.yml) inventory=inventory/cm4.yml ;;
    *) inventory=inventory/rebuild-lab.yml ;;
  esac
  ansible-playbook -i "$inventory" --syntax-check "$playbook"
done

printf '%s\n' 'Validating the site playbook with the CM4 inventory'
ansible-playbook -i inventory/cm4.yml --syntax-check site.yml
