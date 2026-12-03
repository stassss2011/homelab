# Install the CM4 fan controller

The playbook installs a pinned ARM64 release, applies the CPU and NVMe cooling
settings, and enables the systemd service. It can replace the older
`fan_controller.service` on an existing Pi.

```sh
ansible-playbook -i 'raspberrypi.local,' -u stas fan.yml
```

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
