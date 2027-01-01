#!/bin/sh
set -eu

: "${1:?Usage: sh scripts/check-services.sh HOMELAB_LAN_IP}"
lan_ip=$1

check() {
  hostname=$1.olenitut.pp.ua
  if ! address=$(dig +short +time=3 +tries=1 "@$lan_ip" "$hostname" A) ||
    [ "$address" != "$lan_ip" ]; then
    printf '%s: expected DNS address %s, got %s\n' "$hostname" "$lan_ip" "${address:-no answer}" >&2
    return 1
  fi

  # TYPE65 is HTTPS, including on older versions of dig shipped with macOS.
  for type in AAAA TYPE65; do
    if ! reply=$(dig +noall +comments +time=3 +tries=1 "@$lan_ip" "$hostname" -t "$type") ||
      ! printf '%s\n' "$reply" | grep -q 'status: NOERROR,' ||
      ! printf '%s\n' "$reply" | grep -q 'ANSWER: 0,'; then
      printf '%s: expected an empty NOERROR answer for %s\n' "$hostname" "$type" >&2
      return 1
    fi
  done

  if ! status=$(curl -q --silent --show-error --noproxy '*' --max-time 10 \
    --output /dev/null --write-out '%{http_code}' --resolve "$hostname:443:$address" \
    "https://$hostname$2"); then
    printf '%s%s: HTTPS request failed\n' "$hostname" "$2" >&2
    return 1
  fi
  if [ "$status" != 200 ]; then
    printf '%s%s: expected HTTP 200, got %s\n' "$hostname" "$2" "$status" >&2
    return 1
  fi
  printf '%s: DNS (A, AAAA, HTTPS) and trusted HTTPS OK\n' "$hostname"
}

# Report every broken route in one run while still failing the check.
result=0
check home /api/services || result=1
check dockhand /api/health || result=1
check dns / || result=1
check jackett /health || result=1
check torrserver /echo || result=1
check qbittorrent / || result=1
check ha / || result=1
exit "$result"
