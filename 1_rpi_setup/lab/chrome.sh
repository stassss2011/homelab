#!/bin/sh
set -eu

lab=${HOMELAB_LAB_INSTANCE:-homelab-rebuild-check}
domain=olenitut.pp.ua
listen=127.0.0.1:13080
profile="$HOME/.lima/$lab/chrome-preview-pihole"
resolver_state="$HOME/.lima/$lab/chrome-preview-resolver"
config="$HOME/.lima/$lab/ssh.config"
host="lima-$lab"

if [ "$#" -eq 0 ]; then
  set -- "https://home.$domain/"
fi

dns_ip=$(limactl shell "$lab" -- sudo docker inspect homelab-edge-technitium-1 \
  --format '{{(index .NetworkSettings.Networks "homelab-proxy").IPAddress}}')
bridge=$(limactl shell "$lab" -- ip -o route get "$dns_ip" |
  awk '{ for (i = 1; i < NF; i++) if ($i == "dev") { print $(i + 1); exit } }')
case "$bridge" in
  br-*) ;;
  *) printf 'Expected the DNS Docker bridge, got %s\n' "$bridge" >&2; exit 1 ;;
esac

session_dir=$(mktemp -d /tmp/homelab-chrome.XXXXXX)
control="$session_dir/ssh"
dns_configured=
cleanup() {
  status=$?
  trap '' INT TERM HUP
  if [ -n "$dns_configured" ]; then
    if ssh -nT -F "$config" -S "$control" "$host" sudo resolvectl revert "$bridge"; then
      rm -f "$resolver_state" || status=1
    else
      status=1
    fi
  fi
  if [ -S "$control" ]; then
    if ssh -F "$config" -S "$control" -O exit "$host" >/dev/null 2>&1; then
      rm -f "$control" || status=1
    else
      printf 'Could not close the lab SSH tunnel.\n' >&2
      status=1
    fi
  fi
  rmdir "$session_dir" || status=1
  exit "$status"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM HUP

ssh -F "$config" -M -S "$control" -fN -o ExitOnForwardFailure=yes -D "$listen" "$host"
resolver_setting() {
  setting=$(limactl shell "$lab" -- resolvectl "$1" "$bridge") || return
  printf '%s\n' "${setting#*:}" | awk '{$1=$1; print}'
}

current_dns=$(resolver_setting dns)
current_domain=$(resolver_setting domain)
if [ -n "$current_dns$current_domain" ]; then
  previous_resolver=
  if [ -r "$resolver_state" ]; then
    previous_resolver=$(cat "$resolver_state")
  fi
  # Older launchers left no state file. Their exact resolver settings are
  # recognizable on the dedicated Docker bridge.
  if [ "$current_domain" != "~$domain" ] ||
     [ "$(resolver_setting default-route)" != no ] ||
     { [ -n "$current_dns" ] && [ "$current_dns" != "$dns_ip" ] &&
       [ "$previous_resolver" != "$bridge $current_dns" ]; }; then
    printf 'Unrelated resolver settings already exist on %s\n' "$bridge" >&2
    exit 1
  fi
fi

printf '%s %s\n' "$bridge" "$dns_ip" > "$resolver_state"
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

# A relaunch can hand the URL to a preview window left open after Ctrl-C.
# In that case open returns before the original browser exits.
while lock=$(readlink "$profile/SingletonLock"); do
  chrome_pid=${lock##*-}
  case "$chrome_pid" in ''|*[!0-9]*) break ;; esac
  command_line=$(ps -ww -p "$chrome_pid" -o command=) || break
  case "$command_line " in
    *" --user-data-dir=$profile "*) sleep 1 ;;
    *) break ;;
  esac
done
