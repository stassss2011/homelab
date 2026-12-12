# CM4 backup and recovery

Activate the [local environment](../README.md#local-checks). Run the backup
playbook separately after Home Assistant onboarding and app setup.
Save `CM4_BACKUP_PASSWORD` from the Mac's private `.env` in 1Password before relying
on either repository. Both require it. Editing the variable does not rotate keys.

```sh
python hardware/cm4/playbook.py backup
```

The Pi runs `homelab-backup.timer` daily at 03:30 local time, including after
a missed run. It keeps seven daily snapshots under `/var/lib/homelab-backup/repo`.
This protects against accidental changes. A disk failure requires a verified
off-device copy. A successful local run alone does not confirm cloud sync.

## Contents

- A full Home Assistant backup in `haos.tar`. The collector uses Supervisor
  through the guest agent and removes only the guest archive it just generated.
- Dockhand SQLite online backup, encryption key, Compose project and stacks.
- Technitium state, TLS keys, runtime credentials and configuration in
  `/opt/homelab-edge`, plus Jackett and TorrServer configuration volumes.
- Live application files are copied while services run. Only Dockhand's SQLite
  database and the native Home Assistant archive have application-specific
  snapshot steps. This is not a disk image or an atomic snapshot of every service.

Keep the Mac's `.env`, SSH recovery material, router settings and a copy of
the provisioning repository separately. The job excludes these, the guest
disk, the restic password and the cloud token. Plaintext work files are
temporary and restricted to root. Check for leftover `work.*` directories
under `/var/lib/homelab-backup` after power loss.

## Connect OneDrive

Use the backup role's pinned ARM64 rclone executable. The older Raspberry Pi
OS package can create folders but fails on OneDrive uploads. The upstream
[rclone changelog](https://rclone.org/changelog/#v1-65-1-2024-01-08) documents the upload fix.

On the Mac, open an SSH session with a loopback-only port forward. In that
session create an rclone remote named `cloud` for Microsoft OneDrive.
In advanced options set [access_scopes](https://rclone.org/onedrive/#onedrive-access-scopes)
to `Files.ReadWrite offline_access`. This grants read and write access to the
signed-in user's files and allows unattended refresh. The backup uses only
`Homelab/CM4-restic`, but the permission covers the user's other files too.
Select browser authorization and follow the local URL on the Mac.
Select the same OneDrive account and drive when recovering an existing backup.
Do not paste tokens into chat or commit rclone configuration.

```sh
ssh -L 127.0.0.1:53682:127.0.0.1:53682 stas@raspberrypi.local
sudo /usr/local/lib/homelab-backup/rclone --config /etc/homelab-backup/rclone.conf config
sudo chmod 600 /etc/homelab-backup/rclone.conf
sudo systemctl start homelab-backup.service
# Only initialize an empty, new cloud destination. Skip init-drive for an existing repository.
sudo homelab-backup init-drive
sudo homelab-backup enable-drive
```

The encrypted [restic repository](https://restic.readthedocs.io/en/stable/030_preparing_a_new_repo.html)
is `rclone:cloud:Homelab/CM4-restic`. Enabling sync copies snapshots, reads back
the repository, verifies a restore, then creates `/etc/homelab-backup/drive-enabled`.
The nightly job copies local snapshots when this marker exists. Each Sunday
it checks both repositories, verifies restores separately and retains 14 daily, 8 weekly
and 6 monthly cloud snapshots. A failed cloud copy fails the job and leaves
the local backup intact. Check available disk space and the provider's trash
if remote usage grows.

## Check and restore

Run these on the Pi. Verification uses a private temporary directory and
never overwrites running services.

```sh
systemctl list-timers homelab-backup.timer
sudo journalctl -u homelab-backup.service -n 30
sudo homelab-backup verify
sudo test -f /etc/homelab-backup/drive-enabled && sudo homelab-backup verify-drive
```

After losing the SSD, provision a new host, recover the password from
1Password and reconnect the same remote without initializing it. To extract
a backup into an empty directory, run as root on the recovery host.

```sh
umask 077
export PATH=/usr/local/lib/homelab-backup:$PATH
export RESTIC_PASSWORD_FILE=/etc/homelab-backup/password
export RCLONE_CONFIG=/etc/homelab-backup/rclone.conf
export RESTIC_REPOSITORY=rclone:cloud:Homelab/CM4-restic
# For local recovery use RESTIC_REPOSITORY=/var/lib/homelab-backup/repo
restic snapshots --tag cm4
target=$(mktemp -d /var/tmp/cm4-restore.XXXXXXXX)
restic restore latest --tag cm4 --verify --target "$target"
/usr/local/sbin/homelab-snapshot.py verify "$target"
printf '%s\n' "$target"
```

Use Home Assistant's restore flow to import `haos.tar`. For a container,
stop the affected service, preserve its existing data, then restore from
the corresponding relative path under the recovery directory with file
ownership preserved. Keep Dockhand's database and encryption key together.
Use a fresh database directory to avoid stale SQLite WAL and SHM files.
Restart affected services and verify logins. From the Mac, run
`sh scripts/check-services.sh 192.168.0.3`. Protect extracted secrets and
remove the temporary recovery copy after confirming the restore.
