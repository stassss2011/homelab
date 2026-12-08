#!/bin/sh
set -eu

cd "$(dirname "$0")/../.."
work=$(mktemp -d)
project=homelab-smoke-$(printf '%s' "${work##*.}" | tr '[:upper:]' '[:lower:]')

compose() {
  docker compose -p "$project" -f "$work/apps/compose.yaml" -f - "$@" <<EOF
services:
  homepage:
    environment:
      LOG_TARGETS: stdout
    labels:
      traefik.enable: 'false'
  jackett:
    labels: &local-probe
      traefik.enable: 'false'
      homepage.group: ''
      homepage.name: ''
  torrserver:
    labels: *local-probe
networks:
  proxy:
    name: $project-proxy
    external: false
EOF
}

cleanup() {
  compose down --volumes || true
  rm -rf "$work"
}

trap cleanup EXIT
cp -R stacks/apps "$work/apps"
export HOMELAB_HOMEPAGE_DATA="$work/homepage-data"
mkdir -p "$HOMELAB_HOMEPAGE_DATA/jackett"
chmod 0777 "$HOMELAB_HOMEPAGE_DATA/jackett"
touch "$HOMELAB_HOMEPAGE_DATA/jackett/key" "$HOMELAB_HOMEPAGE_DATA/technitium-token"
printf '[]\n' > "$HOMELAB_HOMEPAGE_DATA/home-assistant-widgets.json"
compose up --detach --wait --wait-timeout 120 homepage jackett torrserver
compose run --rm --no-deps media-setup

compose exec -T homepage node --input-type=module -e '
  const checks = [
    ["http://127.0.0.1:3000/api/services", "home.olenitut.pp.ua"],
    ["http://jackett:9117/health", "jackett"],
    ["http://torrserver:8090/echo", "torrserver"],
  ];
  for (const [url, host] of checks) {
    const response = await fetch(url, { headers: { Host: host }, signal: AbortSignal.timeout(5000) });
    if (!response.ok) throw new Error(`${url} returned HTTP ${response.status}`);
    console.log(`${url} returned HTTP ${response.status}`);
  }
'
