# Raspberry Pi Service Stack

`docker-compose.yml` aggregates local workloads for the Pi. Adjust host-specific settings via Ansible group vars or compose overrides before running the playbook.

## Services
- **Telemetry**: Mosquitto MQTT broker and Prometheus node exporter.
- **Media Helpers**: Jackett for index searching, Torrserver for torrent-to-HTTP streaming.
- **Monitoring**: Speedtest Tracker for ISP benchmarking.

Persistent data lives under `/opt/gitops/rpi/...` once deployed; the Ansible role pre-creates the directories.
