# Clean CM4 install on the existing SSD

**Flashing erases the entire Pi SSD.** This procedure starts fresh, including
Home Assistant and all application data. It assumes you can discard the
previous installation. Before reimaging a working system, verify the
[off-device backup](../../docs/backups.md#check-and-restore). Run commands
from the checkout root with the [local tools](../../README.md#local-checks)
installed and the virtual environment active.

## Before writing

- Confirm the carrier, SSD interface and existing EEPROM boot order. If the
  current Pi boots from the same interface, leave the EEPROM alone. Otherwise
  check `vcgencmd bootloader_config` on the existing system and follow the
  [Compute Module bootloader guide](https://www.raspberrypi.com/documentation/computers/compute-module.html#modify-the-bootloader-configuration).
  Return the boot jumper or switch to normal for booting. Disconnect other
  boot media where possible.
- Confirm the CM4 has Wi-Fi for SSH fallback and enough memory for a 2 GiB
  guest **plus** Linux and the containers. Arrange local console access in
  case networking fails.
- Reserve `192.168.0.3` for Ethernet and `192.168.0.5` for Wi-Fi. Traefik,
  DNS and the HA trusted proxy use the wired address. Reserve `192.168.0.10`
  for guest MAC `52:54:00:19:fb:1f`. Check the guest settings against the
  [production inventory](../../ansible/inventories/production/cm4.yml).
  Keep a working independent DNS resolver available during bootstrap.
- Restrict service access to trusted clients before starting the stacks.
  The Jackett and TorrServer routes expose admin functions and can reveal the
  Jackett key. Keep guest networks and the public internet out.

## Prepare logins

The local `.env` stores passwords in plaintext. Keep it private (mode `0600`)
and out of Git. Save a copy of each login in 1Password for recovery.

For a clean install, run the helper once. It creates `.env` from
[the template](../../.env.example) if needed and fills missing CM4 passwords
with 12 random letters and digits. It preserves existing values. You can
also fill the fields from 1Password before running the helper.

```sh
python3 hardware/cm4/prepare-passwords.py
```

| Local variable | Username | Where to use it |
| --- | --- | --- |
| `CM4_PI_PASSWORD` | `stas` | Imager, local console and sudo. Use a public key for SSH. |
| `CM4_HOME_ASSISTANT_PASSWORD` | `stas` | Create the owner during Home Assistant onboarding. |
| `CM4_DOCKHAND_ADMIN_PASSWORD` | `stas` | Ansible creates the administrator and checks login on each run. |
| `CM4_TECHNITIUM_ADMIN_PASSWORD` | `admin` | Ansible supplies the initial DNS password and the DNS sync uses it. |
| `CM4_BACKUP_PASSWORD` | — | Decrypt the [restic repositories](../../docs/backups.md). Keep a separate copy in 1Password. |

For an existing installation, restore the saved passwords from 1Password
before running Ansible. Editing `.env` alone does not rotate service passwords.

Homepage, Jackett and TorrServer have no additional sign-in on the trusted LAN.
The router or firewall must restrict access from other networks.

## Identify the SSD

If the Pi is running, record the SSD model, serial and capacity with
`lsblk -b -o NAME,MODEL,SERIAL,SIZE,MOUNTPOINTS`. If the Pi provides LAN DNS,
switch clients to a temporary resolver before shutting it down.

Shut down the Pi, disconnect power and connect the SSD to the Mac with a
compatible adapter. Decline any prompt to initialize the disk. Run
`diskutil list external physical` and confirm which disk is the Pi SSD.
Disconnect unrelated external drives if there is any ambiguity.

## Prepare and flash

Use [Raspberry Pi Imager 2.x](https://www.raspberrypi.com/software/). The
[manifest](imager.json) pins Raspberry Pi OS Lite 64-bit Trixie to the
[2026-12-11 release](https://downloads.raspberrypi.com/raspios_lite_arm64/images/raspios_lite_arm64-2026-12-11/2026-12-11-raspios-trixie-arm64-lite.os.json).
The helper downloads the archive if needed, checks both SHA-256 hashes and
sizes, and writes a local manifest. It never writes to an SSD.

```sh
python3 hardware/cm4/prepare-image.py
open .artifacts/cm4/cm4.rpi-imager-manifest
```

1. Select **Raspberry Pi 4** and **Homelab CM4 — Raspberry Pi OS Lite (64-bit)**.
   If needed, load the manifest under **App Options → Content Repository →
   Edit → Use custom file**. Selecting the raw archive via **Use custom**
   loses the [customization metadata](https://github.com/raspberrypi/rpi-imager/blob/v2.0.12/doc/local_json/README.md).
2. Match the recorded SSD model and capacity to the target in Imager. Set hostname
   `raspberrypi`, user `stas`, the password from `CM4_PI_PASSWORD`, SSH public-key
   authentication only, Wi-Fi credentials and the correct country. Select English
   and Europe/Kyiv. **Stop if customization is unavailable.**
3. Let Imager write and verify the SSD. Eject it, reconnect it to the
   powered-off Pi, attach Ethernet and power on.

## First boot on the Pi

Check the new SSH host key against the Pi's console before accepting it or
replacing an old entry. Use the reserved wired IP if mDNS is unavailable.

```sh
ssh stas@raspberrypi.local
cloud-init status --wait
sudo -v
lsblk -o NAME,MODEL,SERIAL,SIZE,MOUNTPOINTS
free -h
ls -l /dev/kvm
cat /sys/fs/cgroup/cgroup.controllers
nmcli -f NAME,TYPE,DEVICE connection show
ip -br -4 address
```

Verify both `/` and `/boot/firmware` are on the intended SSD, `/dev/kvm` exists,
and the wired interface is `eth0`. Confirm SSH works on the Wi-Fi address
from another terminal. With multiple profiles set `homelab_fallback_profile`
in inventory. Otherwise the role expects exactly one saved Wi-Fi profile.

The pinned kernel includes memory cgroups, but its CM4 device tree supplies
`cgroup_disable=memory`. If `memory` is missing above, use
`sudoedit /boot/firmware/cmdline.txt` to append a space and
[`cgroup_enable=memory`](https://github.com/raspberrypi/linux/blob/rpi-6.18.y/kernel/cgroup/cgroup.c)
to the existing single line. Preserve the disk's `root=PARTUUID=...`. Run
`sudo reboot`, reconnect and verify `memory` is listed before continuing.

## Provision from the Mac

Use a clean deployment commit. Dockhand pulls the Compose projects from
`main` every two minutes. Confirm the reviewed stacks are there before
applying. Complete [Prepare logins](#prepare-logins) first.

```sh
sh scripts/validate-config.sh
python hardware/cm4/playbook.py site --list-hosts
```

Expect only `raspberrypi.local`. Set `ACME_EMAIL` and `CF_DNS_API_TOKEN` in the
trusted local `.env`. Scope the token to Zone Read and DNS Edit on
`olenitut.pp.ua`. The CM4 wrapper exports the two admin passwords from `.env`.
Enter `CM4_PI_PASSWORD` at the Ansible become prompt. Production preflight rejects missing
or matching service passwords and requires at least 12 characters each.

```sh
python hardware/cm4/playbook.py preflight
```

Check the [fan procedure](fan.md) first. The Waveshare profile expects an
NVMe sensor. For CPU-only cooling without that sensor, set `cm4_fan_nvme: false`
in inventory. Install cooling before the workloads. The fan playbook can reboot
the Pi to enable I²C.

```sh
python hardware/cm4/playbook.py fan
ssh stas@raspberrypi.local systemctl is-active cm4-fan-controller.service
```

When the fan is active and fallback SSH works, apply the site. The playbook
checks prerequisites again before moving Ethernet to `br0`. If SSH drops,
verify the host on the Wi-Fi address and rerun with
`-e ansible_host=<wifi-ip>` using the actual address.

```sh
python hardware/cm4/playbook.py site
```

## Verify before changing LAN DNS

1. On the Pi, verify the reserved IP is on `br0`. Check `sudo virsh list`
   for HAOS, `sudo docker ps -a` for a successful media setup exit (0), and
   `sudo test -s /opt/homelab-edge/homepage/jackett/key` for its output.
2. When Core finishes installing, open <http://192.168.0.10/> and create
   the `stas` owner using `CM4_HOME_ASSISTANT_PASSWORD`.
   Under **Settings → System → Network → HTTP server**,
   enable **Trust X-Forwarded-For** and add only the Pi's wired IPv4 address
   to **Trusted proxies**. Confirm after restart. See the
   [reverse proxy guide](https://www.home-assistant.io/integrations/http/#reverse-proxies).
3. Reapply the same site playbook to check convergence. Reboot the Pi, confirm
   the lease and services persist, and repeat the fan check. With HAOS running,
   unplug Ethernet and start a **new** SSH session to the Wi-Fi IP. Check
   `ip route get <Mac-IP>` uses Wi-Fi. Reconnect and verify the preferred route
   returns to `br0`.
4. From the Mac, test all six names against the Pi directly.

   ```sh
   pi_ip=$(ssh stas@raspberrypi.local ip -o -4 addr show dev br0 | awk '{split($4, a, "/"); print a[1]}')
   sh scripts/check-services.sh "$pi_ip"
   ```

5. Point one trusted client at the Pi for DNS. Check normal resolution and
   trusted HTTPS with `curl -fsS -o /dev/null https://home.olenitut.pp.ua/api/services`
   and verify unrelated domains still resolve. Only then change the router's
   DHCP DNS settings. Renew a client lease and repeat the check.

## After verification

Configure [backups](../../docs/backups.md) and verify a restore from OneDrive.
See [Deye telemetry](../../docs/services.md#verify-local-deye-telemetry)
and [Renovate](../../docs/renovate.md). Confirm the router's internet egress
block before joining the Deye logger to the LAN.
