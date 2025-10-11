# Cloud Service Stack

All cloud-hosted containers are defined via the aggregated `docker-compose.yml`, which includes one per-folder compose file. Populate `.env` (copy from `.env.example`) with your domain, credentials, and tokens, then run the Ansible playbook to deploy everything under `/opt/gitops/cloud`.

## Services
- **Reverse Proxy & TLS**: Traefik with DuckDNS/Let’s Encrypt automation.
- **Automation**: Watchtower auto-updates containers; Autoheal restarts unhealthy ones.
- **Observability**: Dozzle for container logs, Uptime Kuma for external checks.
- **Portal**: Homepage aggregates links and widget data.
- **Productivity**: Grocy (household ERP), CyberChef (Swiss-army data tool), Stirling PDF, Jupyter notebooks.
- **Operations**: Portainer for Docker UI management.
- **Networking**: Headscale provides the self-hosted Tailscale control plane.

Each service folder stores bind-mounted data/config directories. Ansible ensures the directories exist and syncs the compose assets before running `docker compose up` via the GitOps workflow.
