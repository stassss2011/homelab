# Service operations

From a trusted LAN client with `dig` and `curl`, run the following check
after a deployment. It asks Technitium directly for each of the six service
addresses, checks for empty successful AAAA and HTTPS record responses on
these IPv4-only names, and verifies trusted HTTPS against the Pi.

```sh
sh scripts/check-services.sh 192.168.0.3
```

If these checks pass but a client cannot open a service by name, check the
client’s active DNS servers and renew its DHCP lease. Keep administration
routes restricted to the trusted LAN.

## Zigbee and MQTT

Open [Zigbee2MQTT](https://ha.olenitut.pp.ua/45df7312_zigbee2mqtt) from the
Home Assistant admin sidebar. Enable **Permit join** only while pairing a
device. Close joining after it appears and check its entities in **Settings →
Devices & services → MQTT**.

The [Mosquitto broker](https://www.home-assistant.io/integrations/mqtt/) and
[stable Zigbee2MQTT app](https://github.com/zigbee2mqtt/hassio-zigbee2mqtt)
run in HAOS with automatic startup and watchdogs. Supervisor supplies MQTT
credentials. MQTT and the Zigbee2MQTT frontend have no published LAN ports.
Both services go offline when the HAOS VM stops.

The SMLIGHT SLZB-MR5U uses radio 1 on `tcp://192.168.0.11:6638` with the
`ember` adapter, 115200 baud, no hardware flow control and Zigbee channel 20.
Keep this address stable. Radio 2 is reserved for Thread. Never connect ZHA
to radio 1 while Zigbee2MQTT owns it.

For recovery use the [full HAOS backup](backups.md). Preserve the entire
`/config/zigbee2mqtt` directory, including `configuration.yaml`,
`database.db` and `coordinator_backup.json`. Generating a new network key
can require pairing every device again. Keep these files out of Git.
For maintenance use the HA CLI or the [Supervisor socket](https://www.home-assistant.io/more-info/supervisor-token/)
inside Core.

## Verify local Deye telemetry

This optional integration is outside the automated deployment. Previous
testing with [Solarman](https://github.com/davidrapan/ha-solarman/tree/84982c5be1cda2c9642d87dd37e2bffd4aef6b83)
and Home Assistant Core 2026.12.0 returned 57 sensor values. For this
single-phase inverter use the logger’s LAN address, TCP port `8899`,
`deye_hybrid.yaml` and Modbus ID `1`. Discovery uses UDP port `48899`.

Discovery may also attempt to change the logger’s network settings over
HTTP. Restrict guest access to the two ports above. On `br0`, a tested
nftables `bridge` rule matched the guest tap and logger addresses, blocking
IPv4 and IPv6 management access from the guest while preserving separate
admin access. Verify the logger’s internet block on the router separately.

## Discover services from Compose

For Docker apps, opt in with `traefik.enable: 'true'` and an exact
`traefik.http.routers.<router>.rule` value such as ``Host(`app.olenitut.pp.ua`)``.
The DNS timer reads labels directly from running containers and reconciles
their records through the Technitium API every 30 seconds. It manages
single-level names in the service domain. The HAOS file-provider route adds
its own record. Technitium resolves other names recursively and applies the
list of blocklists in `homelab_dns_blocklists`, including StevenBlack's hosts
list.

The sync installs Technitium's [NO DATA app](https://github.com/TechnitiumSoftware/DnsServer/blob/v15.6.2/Apps/NoDataApp/App.cs)
from a checksum-pinned archive on first use. Each managed IPv4 name gets an
APP record to answer missing record types with an empty `NOERROR` response.
Without this, the forwarder can return a public `NXDOMAIN` for a local name.
The parent zone continues to forward other names, including the wildcard
certificate's `_acme-challenge` TXT lookup. The timer removes its APP record
when a service disappears and leaves manually created records alone.

Add `homepage.group`, `homepage.name`, and `homepage.href` alongside the
Traefik labels to make the app appear on Homepage. Its local socket proxy
allows container-list reads for discovery and status. Home Assistant is a
libvirt guest and has an explicit Homepage link. Its integrations use native
LAN discovery on a bridged network.

Homepage shows Traefik routing counts, Technitium query statistics, Jackett
indexer status, app availability, and Docker CPU, memory, and network usage.
The app icons are served locally from [Dashboard Icons](https://github.com/homarr-labs/dashboard-icons/tree/a3b1928ca23eb004d33577c7473474aeb0d58bef/png).
The DNS sync creates a read-only Technitium account for Homepage. The media
setup job shares Jackett's instance key in the dashboard's private runtime
directory.

For Home Assistant entity and automation counts, set `HOMEPAGE_HA_TOKEN`
in the private `.env` and run `python hardware/cm4/playbook.py infrastructure`.
Use a token from the Home Assistant instance the dashboard serves.

## Media streaming

The Compose stack connects TorrServer to the local Jackett Torznab endpoint.
The setup service reads Jackett's instance key from its data volume, checks
the connection, and preserves the other TorrServer search sources. Configure
the indexers you want to use in Jackett.

The media stack runs TRAWL. Jackett sets its **FlareSolverr API URL** to
`http://trawl:8191` on startup and reaches it over their shared Docker network.
TRAWL supports the form POST used by the RuTracker indexer. The Compose smoke
test calls TRAWL's API against Jackett's local health endpoint.

Keep TorrServer's admin route private. Its settings and Torznab download
links can include the Jackett API key. A browser-facing catalog needs
server-side filtering for those responses.

## Seedbox

Dockhand deploys qBittorrent with the apps stack. Traefik, Technitium and
Homepage discover its private Web UI at `https://qbittorrent.olenitut.pp.ua/`.
With a fresh volume, Dockhand's container logs show a temporary `admin`
password. Sign in and set `CM4_QBITTORRENT_PASSWORD` from the private `.env`
on the Web UI tab in qBittorrent's settings. The `qbittorrent` volume stores
settings and torrent state. The `seedbox-downloads` volume stores the payloads
separately on the Pi's SSD.

The seedbox uses the tracker for peer discovery. DHT, PeX and local discovery
are disabled because Toloka releases can arrive without the private flag.
The queue allows three simultaneous downloads, with no cap on the number of
active seeds. The startup script applies these preferences to the saved config.

The peer listener uses `51431/tcp` and `51431/udp`. Forward those ports on the
router only if you want incoming peers over IPv4. The Web UI uses private HTTPS.
