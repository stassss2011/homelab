# Homelab

Git records the desired configuration. Ansible applies it from a clean checkout
of a known commit. Make configuration changes in the repo first and rerun the
playbook to verify that the host converges without further changes.

The [CM4 fan playbook](1_rpi_setup/ansible/README.md) is the first managed part of
the setup. Its CM4 inventory records the package version and checksum. Future
service roles should also keep deployed versions in Git.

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

From the repo root, put `DOCKHAND_ADMIN_USER` and `DOCKHAND_ADMIN_PASSWORD` in
the Git-ignored `.env` file. Use a lab-only password and set the file mode to
`0600`. Keep the same values when reapplying to an existing lab; this setup uses
them to create the first account and verify login on subsequent runs.

```sh
ansible-galaxy collection install -r 1_rpi_setup/ansible/requirements.yml
set -a
. ./.env
set +a
ansible-playbook -i 1_rpi_setup/ansible/inventory/lab.yml \
  1_rpi_setup/ansible/infrastructure.yml
```

Open Dockhand at <http://127.0.0.1:13000> while this SSH tunnel is running:

```sh
ssh -F "$HOME/.lima/homelab-lab/ssh.config" -S none -N \
  -o ExitOnForwardFailure=yes -L 127.0.0.1:13000:127.0.0.1:3000 lima-homelab-lab
```
