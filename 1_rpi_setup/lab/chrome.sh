#!/bin/sh
set -eu

lab=${HOMELAB_LAB_INSTANCE:-homelab-rebuild-check}
domain=olenitut.pp.ua
listen=127.0.0.1:13080
profile="$HOME/.lima/$lab/chrome-preview-pihole"
config="$HOME/.lima/$lab/ssh.config"
host="lima-$lab"

if [ "$#" -eq 0 ]; then
  set -- "https://home.$domain/"
fi

dns_ip=$(limactl shell "$lab" -- sudo docker inspect homelab-edge-pihole-1 \
  --format '{{(index .NetworkSettings.Networks "homelab-proxy").IPAddress}}')
bridge=$(limactl shell "$lab" -- ip -o route get "$dns_ip" |
  awk '{ for (i = 1; i < NF; i++) if ($i == "dev") { print $(i + 1); exit } }')
case "$bridge" in
  br-*) ;;
  *) printf 'Expected the Pi-hole Docker bridge, got %s\n' "$bridge" >&2; exit 1 ;;
esac

session_dir=$(mktemp -d /tmp/homelab-chrome.XXXXXX)
control="$session_dir/ssh"
dns_configured=
cleanup() {
  status=$?
  if [ -S "$control" ]; then
    ssh -F "$config" -S "$control" -O exit "$host" >/dev/null || status=1
  fi
  if [ -n "$dns_configured" ]; then
    limactl shell "$lab" -- sudo resolvectl revert "$bridge" || status=1
  fi
  rmdir "$session_dir" || status=1
  exit "$status"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM HUP

ssh -F "$config" -M -S "$control" -fN -o ExitOnForwardFailure=yes -D "$listen" "$host"
for setting in dns domain; do
  current=$(limactl shell "$lab" -- resolvectl "$setting" "$bridge")
  case ${current#*:} in
    *[![:space:]]*) printf 'Resolver settings already exist on %s\n' "$bridge" >&2; exit 1 ;;
  esac
done

dns_configured=1
limactl shell "$lab" -- sudo resolvectl domain "$bridge" "~$domain"
limactl shell "$lab" -- sudo resolvectl default-route "$bridge" no
limactl shell "$lab" -- sudo resolvectl dns "$bridge" "$dns_ip"

case "$1" in
  http://*|https://*)
    authority=${1#*://}
    case ${authority%%[/?#]*} in
      "$domain"|*."$domain"|"$domain":*|*."$domain":*)
        if ! curl -q --silent --show-error --noproxy '' --socks5-hostname "$listen" \
          --connect-timeout 4 --max-time 8 --output /dev/null -- "$1"; then
          printf 'The lab page is unreachable through the tunnel. Check the LAN address of %s.\n' "$lab" >&2
          exit 1
        fi
        ;;
    esac
    ;;
esac

pac=$(base64 <<EOF | tr -d '\n'
function FindProxyForURL(url, host) {
  host = host.toLowerCase();
  if (host.slice(-1) === ".") host = host.slice(0, -1);
  return host === "$domain" || dnsDomainIs(host, ".$domain")
    ? "SOCKS5 $listen" : "DIRECT";
}
EOF
)

open -n -W -a 'Google Chrome' --args \
  --user-data-dir="$profile" --no-first-run --no-default-browser-check \
  "--proxy-pac-url=data:application/x-ns-proxy-autoconfig;base64,$pac" "$@"
