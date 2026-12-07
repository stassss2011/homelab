#!/bin/sh
set -eu

: "${1:?Usage: sh 1_rpi_setup/lab/check-services.sh HOMELAB_LAN_IP}"
lan_ip=$1

check() {
  hostname=$1.olenitut.pp.ua
  if ! address=$(dig +short +time=3 +tries=1 "@$lan_ip" "$hostname" A) ||
    [ "$address" != "$lan_ip" ]; then
    printf '%s: expected DNS address %s, got %s\n' "$hostname" "$lan_ip" "${address:-no answer}" >&2
    return 1
  fi

  status=$(curl -q --silent --show-error --noproxy '*' --max-time 10 \
    --output /dev/null --write-out '%{http_code}' --resolve "$hostname:443:$address" \
    "https://$hostname$2")
  if [ "$status" != 200 ]; then
    printf '%s%s: expected HTTP 200, got %s\n' "$hostname" "$2" "$status" >&2
    return 1
  fi
  printf '%s: DNS and trusted HTTPS OK\n' "$hostname"
}

check home /api/services
check dockhand /api/health
check pihole /admin/login
check jackett /health
check torrserver /echo
check ha /
