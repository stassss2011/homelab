# Install the CM4 fan controller

The playbook installs an ARM64 release from GitHub, checks its SHA-256 checksum,
and applies the CPU and NVMe cooling settings. It can replace the older
`fan_controller.service` on an existing Pi.

## Deploy the homelab CM4

Activate the [local environment](../../README.md#local-checks) and run
the playbook from the root of a reviewed checkout.

```sh
python hardware/cm4/playbook.py fan
```

The CM4 inventory pins the version and the package SHA-256 in Git. For an
upgrade or rollback, update both together in the inventory and apply that
commit. The playbook uses the committed checksum to verify the downloaded
package. With `cm4_fan_load_i2c_dev` enabled in the CM4 inventory, Ansible loads
`i2c-dev` and configures it to load on each boot.

Pass `-e ansible_host=<Pi-IP>` if mDNS is unavailable. The target
needs SSH, Python, Debian ARM64, and sudo. On a fresh image, the role enables
VideoCore I²C and reboots if the device node is missing and it changed the
boot configuration. Choose a maintenance window when targeting a live Pi.

The role defaults to the Waveshare CM4 profile and requires an NVMe sensor.
For a CPU-only board pass `-e '{"cm4_fan_nvme": false}'`. Hardware watchdog
mode can be enabled using `cm4_fan_watchdog` and a poll interval of at most
1,000 ms. Test watchdog recovery on that board first.

See the [controller repo](https://github.com/stassss2011/cm4-fan-controller)
for configuration and release information.
