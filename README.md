# Homelab

Git records the desired configuration. Ansible applies it from a clean checkout
of a known commit. Make configuration changes in the repo first and rerun the
playbook to verify that the host converges without further changes.

The [CM4 fresh-SSD checklist](1_rpi_setup/README.md) covers deployment and
verification on the Pi. The [CM4 fan playbook](1_rpi_setup/ansible/README.md)
uses the package version and checksum from the CM4 inventory.

Keep secrets and application data backups in encrypted storage outside the
public repository. The rebuild needs both the Git configuration and backups
for services whose state should be restored.

## Staging on an Apple Silicon Mac

With Lima and Ansible installed, create the lab from the pinned Debian 13 ARM64
image and verify Ansible can connect:

```sh
limactl start --tty=false --name homelab-lab 1_rpi_setup/lab/lima.yaml
ansible -i 'lima-homelab-lab,' lima-homelab-lab -m ansible.builtin.ping \
  --ssh-common-args="-F $HOME/.lima/homelab-lab/ssh.config"
```

Use `limactl shell homelab-lab` for a shell. The `lab0` interface has the IP
your Mac can use to reach services in the VM:

```sh
limactl shell homelab-lab ip -4 -brief address show dev lab0
```

The lab uses a private network with outbound access. When adding shared roles,
test them here with lab addresses and credentials before targeting the CM4.
Run the fan playbook on the CM4, where it can access the fan controller and
temperature sensors.

Use English and the `Europe/Kyiv` timezone for the host, service interfaces, and
schedules wherever each service supports them. The infrastructure playbook
applies these defaults to the host and the managed Dockhand account.

### Apply the lab infrastructure

From the repo root, create the Git-ignored `.env` from the template if it
does not exist yet.

```sh
if [ ! -e .env ]; then install -m 0600 .env.example .env; fi
```

Fill in `DOCKHAND_ADMIN_USER`, `DOCKHAND_ADMIN_PASSWORD`, and
`TECHNITIUM_ADMIN_PASSWORD` with lab credentials. Keep the Dockhand credentials
the same on subsequent runs because Ansible uses them to verify login.

```sh
ansible-galaxy collection install -r 1_rpi_setup/ansible/requirements.yml
set -a
. ./.env
set +a
ansible-playbook -i 1_rpi_setup/ansible/inventory/lab.yml \
  1_rpi_setup/ansible/infrastructure.yml
```

The lab inventory selects the VM's LAN interface and the `olenitut.pp.ua`
domain. Ansible uses the same service names with the Pi's LAN address when
deployed there. Ansible bootstraps Dockhand and writes the local edge settings
and secrets. Dockhand deploys Traefik and Technitium from
`stacks/edge/compose.yaml`. Technitium serves DNS on TCP and UDP port 53. Traefik serves HTTP
on port 80 and routes by hostname. To test both from the Mac, set `lab_ip` to
the VM's `lab0` IP.

```sh
lab_ip=$(limactl shell homelab-lab ip -o -4 address show dev lab0 | awk '{split($4, a, "/"); print a[1]}')
dig "@$lab_ip" dockhand.olenitut.pp.ua +short
dig "@$lab_ip" dns.olenitut.pp.ua +short
curl -I --resolve "dockhand.olenitut.pp.ua:80:$lab_ip" http://dockhand.olenitut.pp.ua/
curl -I --resolve "dns.olenitut.pp.ua:80:$lab_ip" http://dns.olenitut.pp.ua/
```

For regular browser access by hostname, resolve these names through the VM's
Technitium server. The router supplies DHCP.
Use the test Chrome launcher to resolve lab hostnames through Technitium. It
opens a separate profile and sends `olenitut.pp.ua` traffic through the VM's
SSH SOCKS tunnel. The VM uses Technitium to resolve those names. Other sites
connect directly from the Mac. Quitting test Chrome or interrupting the
launcher restores the VM's DNS settings. Rerunning the launcher reconnects
an existing test Chrome window. The default opens Homepage on the full
rebuild VM.

```sh
sh 1_rpi_setup/lab/chrome.sh
```

To preview the smaller infrastructure lab, select its VM and start pages.

```sh
HOMELAB_LAB_INSTANCE=homelab-lab sh 1_rpi_setup/lab/chrome.sh \
  https://dockhand.olenitut.pp.ua/login https://dns.olenitut.pp.ua/
```

The lab's existing SSH tunnel also gives you direct Dockhand access at
<http://127.0.0.1:13000>:

```sh
ssh -F "$HOME/.lima/homelab-lab/ssh.config" -S none -N \
  -o ExitOnForwardFailure=yes -L 127.0.0.1:13000:127.0.0.1:3000 lima-homelab-lab
```

### Enable trusted HTTPS

Add `ACME_EMAIL` and `CF_DNS_API_TOKEN` to the local `.env`. The token needs
Zone Read and DNS Edit for the `olenitut.pp.ua` zone. Ansible passes it to
Traefik as a Compose secret. Traefik requests `*.olenitut.pp.ua` through the
DNS-01 challenge and uses Technitium for the DNS-01 precheck.

Set `homelab_acme_environment` in the lab inventory to `staging` and apply that
commit. Staging keeps the HTTP dashboards available and stores its test
certificate separately. Check the staging issuer and wildcard over HTTPS
before committing `production` in the inventory. For the first production
apply, set `homelab_https_redirect: false` to keep HTTP available while Ansible
verifies trusted HTTPS for both dashboards. Then enable the redirect and apply
the final inventory.

Traefik keeps its ACME account and certificate keys in the private `acme`
directory under `/opt/homelab-edge`. Keep that directory with the service's
encrypted backups when configuring recovery. The Technitium data directory is
`/opt/homelab-edge/technitium`. The cutover stops the old Pi-hole service and
keeps its data directory for rollback.

### Test the wired bridge and fallback

Use a separate VM to test NetworkManager with a wired link, a virtual fallback
link, and a management connection for SSH.

```sh
limactl start --tty=false --name homelab-network-check 1_rpi_setup/lab/lima.yaml \
  --set '.networks += [{"vzNAT": true, "interface": "fallback0"}]'
ansible-playbook -i 1_rpi_setup/ansible/inventory/bridge-lab.yml \
  1_rpi_setup/ansible/network.yml
limactl shell homelab-network-check ip -4 route show default
```

The shared bridge role keeps the wired MAC on `br0`. Ethernet uses route
metric 100 and the connected fallback uses 600. The kernel skips the bridge's
routes when its wired port loses carrier. The CM4 inventory automatically
selects the single saved Wi-Fi profile. Set `homelab_fallback_profile` if you
have several. Verify the router's DHCP reservation and Wi-Fi SSH with a
physical cable-unplug test.

### Rehearse the full rebuild

On an Apple M3 or later with macOS 15 or later, start a separate Lima instance
with nested KVM and a second virtual Ethernet link to simulate Wi-Fi fallback.
Use the `main` checkout so the playbook and Dockhand track the same code.

```sh
limactl start --tty=false --name homelab-rebuild-check --nested-virt \
  --cpus 4 --memory 8 --disk 45 \
  --set '.networks += [{"vzNAT": true, "interface": "fallback0"}]' \
  1_rpi_setup/lab/lima.yaml

ansible-galaxy collection install -r 1_rpi_setup/ansible/requirements.yml
set -a
. ./.env
set +a
ansible-playbook -i 1_rpi_setup/ansible/inventory/rebuild-lab.yml \
  1_rpi_setup/ansible/site.yml
```

The rebuild inventory uses a browser-trusted wildcard certificate. After
Dockhand deploys the apps and HAOS finishes starting, check Technitium DNS and
trusted HTTPS for all six service hostnames from the Mac.

```sh
lab_ip=$(limactl shell homelab-rebuild-check ip -o -4 address show dev br0 | awk '{split($4, a, "/"); print a[1]}')
sh 1_rpi_setup/lab/check-services.sh "$lab_ip"
```

Dockhand polls `main` every two minutes. It deploys two Compose projects.
`stacks/edge/compose.yaml` includes Traefik and Technitium.
`stacks/apps/compose.yaml` includes the Homepage module and the media module
with Jackett, TorrServer, and their setup job. Keep each module's relative
config files inside its folder. Change the `homepage.config.revision` label
together with Homepage config to recreate that container on deployment.

If a deployment breaks startup, revert the app change on the branch Dockhand
tracks, wait for its next sync, and rerun the service checks. The lab verified
that Dockhand reported the startup failure and that deploying the revert
restored HTTP while preserving the app's named volume.

HAOS starts from a checksum-pinned ARM64 disk image. On the Pi, it uses the
wired bridge and its own MAC for DHCP. The Lima lab gives it a dedicated
libvirt subnet because the VZ uplink does not lease an address to the nested
guest. The HTTPS endpoint is `ha.olenitut.pp.ua` in both cases. Reapplying the
playbook preserves the guest disk and its NVRAM.

The image pin fixes the starting HAOS disk. During first boot, Supervisor
installs Core from the active release channel and can update itself. The lab
rebuild verified Core `2026.12.0`. Home Assistant provides a separate command
to [install a specific Core version](https://www.home-assistant.io/common-tasks/os/#running-a-specific-version).

For the HAOS lab owner and proxy test, load `HAOS_LAB_ADMIN_USER` and
`HAOS_LAB_ADMIN_PASSWORD` from the local `.env`. Once HAOS finishes downloading
Home Assistant Core, open this SSH tunnel and run the lab settings playbook
from a second terminal with the same `.env` loaded. Node.js 22 or newer is
required on the Mac.

```sh
ssh -F "$HOME/.lima/homelab-rebuild-check/ssh.config" -S none -N \
  -o ExitOnForwardFailure=yes -L 127.0.0.1:18125:192.168.125.10:80 \
  lima-homelab-rebuild-check

ansible-playbook -i 1_rpi_setup/ansible/inventory/rebuild-lab.yml \
  1_rpi_setup/ansible/lab-haos-settings.yml
```

The settings playbook trusts only the lab socket proxy's IPv4 address. It
confirms the changes after Home Assistant answers an authenticated request
through trusted HTTPS.

During first boot, `http://127.0.0.1:18125/supervisor-api/supervisor/logs?lines=100`
shows installation progress while the tunnel is open. If Containerd reports an
unexpected layer digest, compare the SHA-256 and byte count of an independent
download with the registry manifest. A verified layer can be imported into the
guest's Docker content store with
`ctr --namespace moby content ingest --expected-size SIZE --expected-digest sha256:DIGEST REF < layer`.
Supervisor can then resume its normal update. The lab used this recovery for
Supervisor 2026.12.0. [Related Docker issue](https://github.com/moby/moby/issues/53213)

### Verify local Deye telemetry

The disposable HAOS lab verified the community [Solarman integration](https://github.com/davidrapan/ha-solarman/tree/84982c5be1cda2c9642d87dd37e2bffd4aef6b83)
with Home Assistant Core 2026.12.0. Select the logger's LAN address, the
`TCP` transport, port `8899`, the `deye_hybrid.yaml` profile, and Modbus ID
`1` for this single-phase inverter. Discovery uses UDP port `48899`.

The integration can attempt to manage logger network settings over HTTP
during discovery. The lab received 57 sensor values with only TCP `8899`
and UDP `48899` allowed from HAOS to the logger.

For a VM directly attached to `br0`, a separate test used an nftables
`bridge` rule scoped to the guest tap and logger addresses. TCP telemetry
and UDP discovery passed. IPv4 and IPv6 management access from the guest
was blocked, and a separate management client retained access. The router
owns the logger's internet egress policy.

### Check Git-managed updates

GitHub Actions validates the Compose configuration and Ansible playbook syntax
on pushes and pull requests for the rebuild branch. It also starts a fresh
application stack, sets up the Jackett source in TorrServer, and checks the
HTTP endpoints. The runner needs no lab credentials.

```sh
ansible-galaxy collection install -r 1_rpi_setup/ansible/requirements.yml
sh 1_rpi_setup/lab/validate-config.sh
sh 1_rpi_setup/lab/check-apps-startup.sh
```

### Run Renovate locally

The Renovate Compose job targets `stassss2011/homelab` and opens update PRs
against `main`. It reads the checkout's `renovate.json` to check Compose
image pins, the Ansible-managed Dockhand image pin, and GitHub Actions.

Register a private GitHub App you own and install it on `homelab` only. Keep
its PEM outside the checkout. Set `RENOVATE_APP_CLIENT_ID` and the absolute
`RENOVATE_APP_KEY_FILE` path in the local `.env` on the machine running the
command. The runner requests a one-hour token for that repository on each
run. See the [Renovate GitHub App permissions guide](https://docs.renovatebot.com/modules/platform/github/#running-as-a-github-app).

```sh
set -a
. ./.env
set +a
python3 stacks/renovate/run-with-app.py --dry-run=full
```

After the dry run and Pi cutover, set `homelab_renovate_enabled: true` for the
Pi and reconcile its inventory. The installed systemd timer runs daily at
04:00 Europe/Kyiv and catches up after a missed run. Inspect the job with
`journalctl -u homelab-renovate.service`.

Review Renovate PRs before merging them. Reapply Ansible after changing host
settings, local edge settings, or the Dockhand image pin. Dockhand applies
changes under `stacks/edge` and `stacks/apps`.

### Discover services from Compose

For Docker apps, opt in with `traefik.enable: 'true'` and an exact
`traefik.http.routers.<router>.rule` value such as ``Host(`app.olenitut.pp.ua`)``.
The DNS timer reads labels directly from running containers and reconciles
their records through the Technitium API every 30 seconds. It manages
single-level names in the service domain. The HAOS file-provider route adds
its own record. Technitium resolves other names recursively and applies the
list of blocklists in `homelab_dns_blocklists`, including StevenBlack's hosts
list from the previous resolver.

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
in the Git-ignored `.env` and reapply Ansible. The rebuild lab uses
`HOMEPAGE_HA_LAB_TOKEN`. Use a token from the Home Assistant instance that
dashboard serves.

On a running lab, apply the updated infrastructure playbook before switching
Dockhand to the dashboard revision so the runtime directory is ready when
Homepage starts.

### Verify media streaming

The Compose stack connects TorrServer to the local Jackett Torznab endpoint.
The setup service reads Jackett's instance key from its data volume, checks
the connection, and preserves the other TorrServer search sources. Configure
the indexers you want to use in Jackett.

Keep TorrServer's admin route private. Its settings and Torznab download
links can include the Jackett API key. A browser-facing catalog needs
server-side filtering for those responses.

With FFmpeg available on the Mac, run the lab smoke test from the repo root.
It generates a short MP4 and temporarily seeds it on the lab's private Docker
network. It checks the torrent hash, an exact HTTP 206 byte range, and the
full video over trusted Traefik HTTPS. It removes the test torrent by hash.

```sh
python3 1_rpi_setup/lab/media-smoke.py
```

Set `HOMELAB_LAB_INSTANCE` to target another Lima instance running the stack.
