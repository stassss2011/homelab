#!/bin/sh
set -eu

cd "$(dirname "$0")/.."
work=$(mktemp -d "${TMPDIR:-/tmp}/homelab-smoke-XXXXXXXXXX")
project=$(printf '%s' "${work##*/}" | tr '[:upper:]' '[:lower:]')

compose() {
  docker compose --env-file /dev/null -p "$project" -f "$work/apps/compose.yaml" -f - "$@" <<EOF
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
  qbittorrent:
    labels: *local-probe
    ports: !reset []
networks:
  proxy:
    name: $project-proxy
    external: false
EOF
}

cleanup() {
  result=$?
  compose down --volumes || result=$?
  rm -rf "$work"
  exit "$result"
}

trap cleanup EXIT
trap 'exit 1' HUP INT TERM
cp -R stacks/apps "$work/apps"
export HOMELAB_HOMEPAGE_DATA="$work/homepage-data"
mkdir -p "$HOMELAB_HOMEPAGE_DATA/jackett"
# UID 1000 must write here. The parent mktemp directory stays private to the runner.
chmod 0733 "$HOMELAB_HOMEPAGE_DATA/jackett"
touch "$HOMELAB_HOMEPAGE_DATA/jackett/key" "$HOMELAB_HOMEPAGE_DATA/technitium-token"
printf '[]\n' > "$HOMELAB_HOMEPAGE_DATA/home-assistant-widgets.json"
compose up --detach --wait --wait-timeout 120 homepage jackett torrserver trawl qbittorrent
compose run --rm --no-deps media-setup
test -s "$HOMELAB_HOMEPAGE_DATA/jackett/key"
compose exec -T --user 1000:1000 qbittorrent test -w /downloads
compose exec -T jackett jq -e '.FlareSolverrUrl == "http://trawl:8191"' /config/Jackett/ServerConfig.json
solver_response=$(compose exec -T jackett curl -fsS --max-time 45 \
  --json '{"cmd":"request.get","url":"http://jackett:9117/health","maxTimeout":40000}' \
  http://trawl:8191/v1)
printf '%s\n' "$solver_response" | jq -e '.status == "ok" and .solution.status == 200'

# JavaScript template literals must reach Node unchanged.
# shellcheck disable=SC2016
compose exec -T homepage node --input-type=module -e '
  const checks = [
    ["http://127.0.0.1:3000/api/services", "home.olenitut.pp.ua"],
    ["http://jackett:9117/health", "jackett"],
    ["http://torrserver:8090/echo", "torrserver"],
    ["http://qbittorrent:8080/", "qbittorrent"],
  ];
  for (const [url, host] of checks) {
    const response = await fetch(url, {
      headers: { Host: host }, redirect: "error", signal: AbortSignal.timeout(5000),
    });
    if (!response.ok) throw new Error(`${url} returned HTTP ${response.status}`);
    console.log(`${url} returned HTTP ${response.status}`);
  }
  const preferences = await fetch("http://qbittorrent:8080/api/v2/app/preferences", {
    redirect: "error", signal: AbortSignal.timeout(5000),
  });
  if (preferences.status !== 403) throw new Error("qBittorrent API must require authentication");
'
