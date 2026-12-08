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
select the new SSD. Set the hostname to `raspberrypi`, create the `stas`
user, and configure SSH public-key access and Wi-Fi. Select English and
`Europe/Kyiv` where Imager offers regional settings. Keep the existing SSD
available for rollback.

The pinned image ships the CM4 device tree and ARM64 kernel
`6.18.65+rpt-rpi-v8` with KVM, memory cgroups, and CPU sets built in. SSH
into the Pi after the first hardware boot. Check that `/dev/kvm` exists,
that the cgroup v2 controller list includes `memory`, and that
NetworkManager lists the Wi-Fi profile created during imaging.

```sh
ssh stas@raspberrypi.local
ls -l /dev/kvm
cat /sys/fs/cgroup/cgroup.controllers
nmcli -f NAME,TYPE,DEVICE connection show
```

## Prepare Ansible on the Mac

Run the following from the root of the reviewed checkout. Fill in the
Dockhand and Technitium credentials, ACME email, and Cloudflare DNS token in
the Git-ignored `.env`. Use the same Dockhand credentials on later runs so
Ansible can verify login.

```sh
if [ ! -e .env ]; then install -m 0600 .env.example .env; fi
ansible-galaxy collection install -r 1_rpi_setup/ansible/requirements.yml
```

## Review and apply the CM4 inventory

The CM4 inventory assigns the new system to the bridge, container, and HAOS
plays. Dockhand's edge and app stacks and the optional Renovate timer track `main`, so merge the
reviewed rebuild there before applying the inventory. Home Assistant OS
reuses the router's `192.168.0.10` reservation for `52:54:00:19:fb:1f`.
The fresh guest serves HTTP on port 80. Traefik publishes it over HTTPS.

The CM4 inventory selects the only saved Wi-Fi profile for SSH fallback. If
there are no saved Wi-Fi profiles, configure Wi-Fi during imaging. If there are
several, set `homelab_fallback_profile` to the intended profile name in the
inventory. Ansible checks this before moving Ethernet to `br0`.

List the plays and their targets from the repository root before cutover.

```sh
ansible-playbook -i 1_rpi_setup/ansible/inventory/cm4.yml \
  1_rpi_setup/ansible/site.yml --list-hosts
```

After selecting the deployment commit and confirming the targets, load the
local `.env` and apply the site playbook from the Mac.

```sh
set -a
. ./.env
set +a
ansible-playbook -i 1_rpi_setup/ansible/inventory/cm4.yml \
  1_rpi_setup/ansible/site.yml
```

## Verify the rebuilt host

1. Reconnect over the wired address and confirm it is assigned to `br0`.
   Unplug Ethernet and test SSH using the Wi-Fi address. Reconnect Ethernet
   and confirm the default route returns to `br0`.
2. Give Dockhand time to deploy the Compose apps from Git. When ready to set up
   Home Assistant, open `http://192.168.0.10/` and create the owner account.
   Under **Settings → System → Network → HTTP server**, enable **Trust
   X-Forwarded-For** and add the Pi's wired `br0` IPv4 address to **Trusted
   proxies**. Save and confirm the settings after Home Assistant restarts.
   See the [Home Assistant reverse proxy documentation](https://www.home-assistant.io/integrations/http/#reverse-proxies).
3. Check all six service names against Technitium and open them through trusted
   HTTPS. Run the existing smoke check with the Pi's wired IPv4 address.

   ```sh
   pi_ip=$(ssh stas@raspberrypi.local ip -o -4 addr show dev br0 | awk '{split($4, a, "/"); print a[1]}')
   sh 1_rpi_setup/lab/check-services.sh "$pi_ip"
   ```

4. Reapply the same Git commit to check convergence. Apply the fan playbook
   separately. It loads `i2c-dev` immediately and configures it to load at
   boot. See the [fan controller procedure](ansible/README.md).
5. After cutover, follow the reviewed [local Deye setup](../README.md#verify-local-deye-telemetry)
   and [Renovate setup](../README.md#run-renovate-locally). Confirm the router's
   internet egress block before joining the Deye logger to the LAN.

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
