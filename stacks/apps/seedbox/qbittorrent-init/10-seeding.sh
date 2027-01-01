#!/bin/sh
set -eu

# LinuxServer creates this file before running custom init scripts.
config=/config/qBittorrent/qBittorrent.conf
temporary=$(mktemp "${config}.XXXXXX")
trap 'rm -f "$temporary"' EXIT

awk -v discovery="${SEEDBOX_PEER_DISCOVERY:?}" \
    -v downloads="${SEEDBOX_MAX_ACTIVE_DOWNLOADS:?}" \
    -v uploads="${SEEDBOX_MAX_ACTIVE_UPLOADS:?}" \
    -v torrents="${SEEDBOX_MAX_ACTIVE_TORRENTS:?}" '
  BEGIN {
    settings["Session\\DHTEnabled"] = discovery
    settings["Session\\PeXEnabled"] = discovery
    settings["Session\\LSDEnabled"] = discovery
    settings["Session\\QueueingSystemEnabled"] = "true"
    settings["Session\\MaxActiveDownloads"] = downloads
    settings["Session\\MaxActiveUploads"] = uploads
    settings["Session\\MaxActiveTorrents"] = torrents
  }
  function write_missing(key) {
    if (in_bittorrent) {
      for (key in settings) {
        if (!(key in written)) print key "=" settings[key]
      }
    }
  }
  /^\[/ {
    write_missing()
    in_bittorrent = ($0 == "[BitTorrent]")
    if (in_bittorrent) found = 1
  }
  in_bittorrent && /=/ {
    key = substr($0, 1, index($0, "=") - 1)
    if (key in settings) {
      if (!(key in written)) print key "=" settings[key]
      written[key] = 1
      next
    }
  }
  { print }
  END {
    if (!found) {
      print ""
      print "[BitTorrent]"
      in_bittorrent = 1
    }
    write_missing()
  }
' "$config" > "$temporary"

if ! cmp -s "$config" "$temporary"; then
  chown "abc:$(id -gn abc)" "$temporary"
  mv "$temporary" "$config"
fi
