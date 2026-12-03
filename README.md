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
