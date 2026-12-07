# RPI Setup

## Pinned image for a new CM4 SSD

The rebuild targets Raspberry Pi OS Lite 64-bit, Debian 13 Trixie, dated
2026-12-05. Download and verify the exact archive from the repository root.

```sh
curl --fail --location --remote-name \
  https://downloads.raspberrypi.com/raspios_lite_arm64/images/raspios_lite_arm64-2026-12-05/2026-12-05-raspios-trixie-arm64-lite.img.xz
shasum -a 256 -c 1_rpi_setup/raspios-lite-arm64.sha256
```

Select the verified archive with **Use custom** in Raspberry Pi Imager and
select the new SSD. Configure `stas`, SSH public-key access, the fallback
Wi-Fi profile, and the `Europe/Kyiv` timezone before the first boot. Keep the
existing SSD available for rollback. See the [lab rebuild](../README.md) for
the shared Ansible playbooks.

The pinned image ships the CM4 device tree and ARM64 kernel
`6.18.65+rpt-rpi-v8` with KVM, memory cgroups, and CPU sets built in. After
the first hardware boot, check that `/dev/kvm` exists and the cgroup v2
controller list includes `memory`.

```sh
ls -l /dev/kvm
cat /sys/fs/cgroup/cgroup.controllers
```

## Review the CM4 inventory

The CM4 inventory assigns the new system to the bridge, container, and HAOS
plays. Dockhand and the optional Renovate timer track `main`, so merge the
reviewed rebuild there before applying the inventory. Home Assistant OS
reuses the router's `192.168.0.10` reservation for `52:54:00:19:fb:1f`.
The fresh guest serves HTTP on port 80 and Traefik publishes it over HTTPS.

List the plays and their targets from the repository root before cutover.

```sh
ansible-playbook -i 1_rpi_setup/ansible/inventory/cm4.yml \
  1_rpi_setup/ansible/site.yml --list-hosts
```

## Archived installation notes

0. Enable boot from USB SSD via [instruction](.\boot_from_usb_ssd.md)
1. Download and install [rpi imager](https://github.com/raspberrypi/rpi-imager/releases)
2. Flash latest Other -> Pi Os Lite
    1. Set username and pass
    2. Configure WiFi
    3. You may need to login via Ethernet and enable wifi

        ```bash
        sudo raspi-config nonint do_wifi_country UA
        ```

3. Run to add docker support (`cmdline.txt`)

    ```bash
    sudo sed -i '$ s/$/ cgroup_enable=cpuset cgroup_memory=1 cgroup_enable=memory/' /boot/firmware/cmdline.txt
    ```

4. Run to add  fan support and turn off LEDs (`config.txt`)

    ```bash
    sudo tee -a /boot/firmware/config.txt > /dev/null <<EOF

    # Enable I2C on the VideoCore
    dtparam=i2c_vc=on

    # Turn off PWR LED
    dtparam=pwr_led_trigger=none
    dtparam=pwr_led_activelow=off

    # Turn off ACT LED
    dtparam=act_led_trigger=none
    dtparam=act_led_activelow=off

    # Turn off Ethernet ACT LED
    dtparam=eth_led0=4

    # Turn off Ethernet LNK LED
    dtparam=eth_led1=4
    EOF
    ```

    ```bash
    sudo sed -i 's/^dtparam=audio=on/#dtparam=audio=on/' /boot/firmware/config.txt
    ```

    ```bash
    sudo sed -i 's/^#\(dtparam=i2c_arm=on\)/\1/' /boot/firmware/config.txt
    ```

5. Enable I2C in raspi-config:

    ```bash
    sudo raspi-config nonint do_i2c 0
    ```

6. Reboot

   ```bash
   sudo reboot
   ```

7. Update & upgrade:

    ```bash
    sudo apt update
    sudo apt upgrade -y
    ```

8. Install `smbus`

    ```bash
    sudo apt install python3-smbus -y
    ```

9. Copy `.fan_control` folder to `~`
10. Check that srcipt works by running:

    ```bash
    sudo /usr/bin/python3 /home/stas/.fan_control/exec/cli.py
    ```

11. Run to enable fan service

    ```bash
    sudo bash -c 'cat > /etc/systemd/system/fan_controller.service <<EOF
    [Unit]
    Description=Fan Controller Service
    After=network.target

    [Service]
    Type=simple
    ExecStart=/usr/bin/python3 /home/stas/.fan_control/exec/main.py
    Restart=always
    SyslogIdentifier=fan_controller
    User=root

    [Install]
    WantedBy=multi-user.target
    EOF'
    ```

    ```bash
    sudo chmod +x /home/stas/.fan_control/exec/main.py
    sudo systemctl daemon-reload
    sudo systemctl enable fan_controller.service
    sudo systemctl start fan_controller.service
    ```

12. Reboot

   ```bash
   sudo reboot
   ```

## References

- <https://www.waveshare.com/wiki/CM4-IO-BASE-B#Fan>
- <https://www.waveshare.com/wiki/CM4_RTC_FAN>

## TO Check

- nvme temp

```bash
sudo nvme smart-log /dev/nvme0n1
```
