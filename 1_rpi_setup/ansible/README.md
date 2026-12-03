# Install the CM4 fan controller

The playbook installs the latest stable ARM64 release from GitHub, checks its
SHA-256 checksum, and applies the CPU and NVMe cooling settings. It can replace
the older `fan_controller.service` on an existing Pi.

```sh
ansible-playbook -i 'raspberrypi.local,' -u stas fan.yml
```

Each run checks for a newer stable release. To use a fixed release, add
`-e cm4_fan_release=0.1.1` or set that variable in inventory.

Use the Pi's address or an inventory host if mDNS is unavailable. The target
needs SSH, Python, Debian ARM64, and sudo. On a fresh image, the role enables
VideoCore I²C and reboots if the device node is missing and it changed the
boot configuration. Choose a maintenance window when targeting a live Pi.

The role defaults to the Waveshare CM4 profile and requires an NVMe sensor.
For a CPU-only board pass `-e '{"cm4_fan_nvme": false}'`. Hardware watchdog
mode can be enabled using `cm4_fan_watchdog` and a poll interval of at most
1,000 ms. Test watchdog recovery on that board first.

See the [controller repo](https://github.com/stassss2011/cm4-fan-controller)
for configuration and release information.
