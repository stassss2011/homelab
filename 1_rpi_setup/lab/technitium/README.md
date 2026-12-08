# Technitium lab trial

This Compose project runs alongside Pi-hole on `homelab-rebuild-check`. Pi-hole
serves the usual DNS port, and Technitium listens on port `1053` on the lab VM.
The sync service reads the existing label-generated hosts file and the Home
Assistant record. It adds and removes only its own records in the Technitium
forwarding zone. Other queries use the public upstreams.

From the repo root on the Mac, copy the experiment to the lab VM.

```sh
limactl shell homelab-rebuild-check -- sudo install -d -m 0700 /opt/homelab-technitium-lab
tar -cf - -C 1_rpi_setup/lab/technitium . |
  limactl shell homelab-rebuild-check -- sudo tar -xf - -C /opt/homelab-technitium-lab
limactl shell homelab-rebuild-check -- sudo bash -se <<'VM'
umask 077
cd /opt/homelab-technitium-lab
if [ ! -s admin-password ]; then openssl rand -hex 24 > admin-password; fi
LAB_IPV4=$(ip -o -4 addr show dev br0 | awk '{split($4, a, "/"); print a[1]}')
export LAB_IPV4
docker compose up -d --wait
VM
```

```sh
dig @192.168.64.10 -p 1053 ha.olenitut.pp.ua A
dig @192.168.64.10 -p 1053 olenitut.pp.ua NS +tcp
sh 1_rpi_setup/lab/chrome.sh https://dns-lab.olenitut.pp.ua/
```

The preview runs its own Homepage instance and reads a token from a private
volume. Its API user can read the dashboard and has no DNS write permissions.
Run `docker compose down` from the experiment directory with the same
`LAB_IPV4` to stop the trial while retaining its state.

The wildcard renewal test used a separate Traefik container and a copy of the
lab staging certificate in temporary storage. It used Technitium for DNS and
the DNS-01 precheck, and a fresh Let's Encrypt staging account forced a new
TXT challenge. Technitium returned the live TXT record, staging issued a new
certificate for `*.olenitut.pp.ua`, and Traefik removed the challenge. The
edge stack's normal ACME stores retained their original checksums.
