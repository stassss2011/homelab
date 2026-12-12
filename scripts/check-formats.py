"""Parse the static and rendered configuration files outside the linters' scope."""

import configparser
import json
import re
import sys
import tomllib
import xml.etree.ElementTree as ET
from pathlib import Path

import yaml


def check_stacks(rendered: Path) -> None:
    inventory = yaml.safe_load(Path("ansible/inventories/production/cm4.yml").read_text())
    host = inventory["all"]["hosts"]["raspberrypi.local"]
    domain = re.escape(host["homelab_service_domain"])
    for stack in ("dockhand", "apps", "edge", "renovate"):
        config = json.loads((rendered / f"{stack}.json").read_text())
        if stack != "renovate":
            proxy = config["networks"]["proxy"]
            if not proxy.get("external") or proxy["name"] != host["homelab_proxy_network"]:
                raise ValueError(f"{stack} must use the external proxy network from inventory")
        for name, service in config["services"].items():
            if not re.search(r"@sha256:[0-9a-f]{64}$", service["image"]):
                raise ValueError(f"Pin the image digest for {stack}/{name}")
            for label, rule in service.get("labels", {}).items():
                if label.startswith("traefik.http.routers.") and label.endswith(".rule"):
                    for hostname in re.findall(r"Host\(`([^`]+)`\)", rule):
                        if not re.fullmatch(rf"[a-z0-9-]+\.{domain}", hostname):
                            raise ValueError(f"{stack}/{name} uses an unexpected host {hostname}")


def main(rendered: Path) -> None:
    check_stacks(rendered)
    for template in Path("ansible/roles").glob("*/templates/*.j2"):
        if not (rendered / template.stem).is_file():
            raise ValueError(f"Add {template} to scripts/render-templates.yml")
    for path in (Path("hardware/cm4/imager.json"), Path("renovate.json")):
        json.loads(path.read_text())

    tomllib.loads((rendered / "config.toml").read_text())
    ET.parse(rendered / "domain.xml")
    for path in rendered.glob("*.nmconnection"):
        configparser.ConfigParser(interpolation=None).read_string(
            path.read_text(), source=str(path)
        )

    # Homepage substitutes the JSON array from a mounted secret before parsing YAML.
    services = Path("stacks/apps/homepage/config/services.yaml").read_text()
    groups = yaml.safe_load(services.replace("{{HOMEPAGE_FILE_HA_WIDGETS}}", "[]"))
    for group in groups:
        for entries in group.values():
            for entry in entries:
                for name, config in entry.items():
                    if "widgets" in config and not isinstance(config["widgets"], list):
                        raise ValueError(f"Expected a list of widgets for {name}")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
