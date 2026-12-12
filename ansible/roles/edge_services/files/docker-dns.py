#!/usr/bin/python3
"""Reconcile Traefik router labels with the local Technitium resolver."""

import ipaddress
import json
import re
import secrets
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

MANAGED = "homelab service discovery"


def api(path, token=None, **params):
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    request = Request(f"http://127.0.0.1:15380/api/{path}", urlencode(params).encode(), headers)
    with urlopen(request, timeout=8) as response:
        data = json.load(response)
    if data["status"] != "ok":
        raise RuntimeError(f"{path}: {data.get('errorMessage', data['status'])}")
    return data


def router_hostnames(domain):
    container_ids = subprocess.check_output(
        ["/usr/bin/docker", "container", "ls", "--quiet", "--filter", "label=traefik.enable=true"],
        text=True,
    ).splitlines()
    if not container_ids:
        return set()

    all_labels = subprocess.check_output(
        [
            "/usr/bin/docker",
            "container",
            "inspect",
            "--format",
            "{{json .Config.Labels}}",
            *container_ids,
        ],
        text=True,
    ).splitlines()
    router_key = re.compile(r"traefik\.http\.routers\.[^.]+\.rule", re.IGNORECASE)
    label = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
    host_rule = re.compile(rf"Host\(`({label}\.{re.escape(domain)})`\)", re.IGNORECASE)
    names = set()
    for container_labels in all_labels:
        for key, value in json.loads(container_labels).items():
            if router_key.fullmatch(key) and (host := host_rule.fullmatch(value)):
                names.add(host.group(1).lower())
    return names


def configure_dns(token, domain, blocklists):
    settings = api("settings/get", token)["response"]
    changed = {}
    if settings["forwarders"]:
        changed["forwarders"] = "false"
    if not settings["enableBlocking"]:
        changed["enableBlocking"] = "true"
    if settings["blockingType"] != "AnyAddress":
        changed["blockingType"] = "AnyAddress"
    lists_changed = set(settings["blockListUrls"] or []) != set(blocklists)
    if lists_changed:
        changed["blockListUrls"] = ",".join(blocklists) or "false"
    if changed:
        api("settings/set", token, **changed)
        print("Updated DNS settings")
    if lists_changed and blocklists:
        api("settings/forceUpdateBlockLists", token)

    zones = api("zones/list", token)["response"]["zones"]
    zone = next((zone for zone in zones if zone["name"] == domain), None)
    if zone is None:
        api("zones/create", token, zone=domain, type="Forwarder", forwarder="this-server")
        print(f"Created forwarding zone {domain}")
    elif zone["type"] != "Forwarder":
        raise RuntimeError(f"{domain} must forward queries without a local override")


def configure_homepage(token, token_file):
    if token_file.is_file():
        return

    user = "homelab-homepage"
    password = secrets.token_urlsafe(32)
    users = api("admin/users/list", token)["response"]["users"]
    if any(item["username"] == user for item in users):
        api("admin/users/delete", token, user=user)
    api("admin/users/create", token, user=user, **{"pass": password})
    api(
        "admin/permissions/set",
        token,
        section="Dashboard",
        userPermissions=f"{user}|true|false|false",
    )
    key = api("user/createToken", user=user, tokenName="Homepage", **{"pass": password})["token"]
    pending = token_file.with_suffix(".new")
    pending.write_text(key)
    pending.replace(token_file)
    print("Created Homepage statistics credential")


def sync_records(token, domain, address, names):
    desired = {(name, address) for name in names}
    records = api("zones/records/get", token, zone=domain, domain=domain, listZone="true")[
        "response"
    ]["records"]
    current = {
        (record["name"], record["rData"]["ipAddress"]): record
        for record in records
        if record["type"] == "A"
    }
    managed = {key for key, record in current.items() if record.get("comments") == MANAGED}

    for name, address in sorted(desired - current.keys()):
        api(
            "zones/records/add",
            token,
            zone=domain,
            domain=name,
            type="A",
            ipAddress=address,
            ttl=30,
            comments=MANAGED,
        )
        print(f"Added {name} {address}")
    for name, address in sorted(managed - desired):
        api("zones/records/delete", token, zone=domain, domain=name, type="A", ipAddress=address)
        print(f"Removed {name} {address}")


def main(config_path):
    config_path = Path(config_path)
    config = json.loads(config_path.read_text())
    domain = config["domain"]
    address = str(ipaddress.IPv4Address(config["address"]))
    names = router_hostnames(domain) | set(config["static_names"])
    root = config_path.parent
    password = (root / "technitium-password").read_text().strip()
    token = api("user/login", user="admin", **{"pass": password})["token"]
    try:
        configure_dns(token, domain, config["blocklists"])
        sync_records(token, domain, address, names)
        configure_homepage(token, root / "homepage/technitium-token")
    finally:
        api("user/logout", token)


if __name__ == "__main__":
    main(*sys.argv[1:])
