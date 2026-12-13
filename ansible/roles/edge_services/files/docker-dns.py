#!/usr/bin/python3
"""Reconcile Traefik router labels with the local Technitium resolver."""

import hashlib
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
NO_DATA = "NO DATA"
NO_DATA_CLASS = "NoData.App"
NO_DATA_URL = "https://download.technitium.com/dns/apps/NoDataApp-v6.zip"
NO_DATA_SHA256 = "472db3b3f368b928538b55056d7d3c79cec48898826ba5f8cb0ebc587d815893"


def api(path, token=None, *, archive=None, **params):
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    url = f"http://127.0.0.1:15380/api/{path}"
    if archive is None:
        body = urlencode(params).encode()
    else:
        url += "?" + urlencode(params)
        boundary = secrets.token_hex(16)
        headers["Content-Type"] = f"multipart/form-data; boundary={boundary}"
        body = (
            f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="app.zip"\r\n'
            "Content-Type: application/zip\r\n\r\n".encode()
            + archive
            + f"\r\n--{boundary}--\r\n".encode()
        )
    with urlopen(Request(url, body, headers), timeout=15) as response:
        data = json.load(response)
    if data["status"] != "ok":
        raise RuntimeError(f"{path}: {data.get('errorMessage', data['status'])}")
    return data


def ensure_no_data(token):
    apps = api("apps/list", token)["response"]["apps"]
    app = next((app for app in apps if app["name"] == NO_DATA), None)
    if app is None:
        with urlopen(NO_DATA_URL, timeout=15) as response:
            archive = response.read()
        if hashlib.sha256(archive).hexdigest() != NO_DATA_SHA256:
            raise RuntimeError("Technitium NO DATA archive checksum mismatch")
        app = api("apps/install", token, name=NO_DATA, archive=archive)["response"]["installedApp"]
    if not any(
        handler["classPath"] == NO_DATA_CLASS and handler["isAppRecordRequestHandler"]
        for handler in app["dnsApps"]
    ):
        raise RuntimeError("Technitium NO DATA handler is unavailable")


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

    # Technitium consults APP only when the requested type has no local answer.
    # Keep the parent forwarder for public names, including _acme-challenge.
    manual = current.keys() - managed
    local = {name for name, _ in desired - manual}
    sync_no_data(token, domain, local, records)


def sync_no_data(token, domain, names, records):
    apps = {r["name"]: r for r in records if r["type"] == "APP"}
    managed = {
        name
        for name, record in apps.items()
        if record.get("comments") == MANAGED
        and record["rData"].get("appName") == NO_DATA
        and record["rData"].get("classPath") == NO_DATA_CLASS
    }
    for name in sorted(managed - names):
        api("zones/records/delete", token, zone=domain, domain=name, type="APP")
        print(f"Removed NO DATA for {name}")
    if names:
        ensure_no_data(token)
    for name in sorted(names - apps.keys()):
        api(
            "zones/records/add",
            token,
            zone=domain,
            domain=name,
            type="APP",
            appName=NO_DATA,
            classPath=NO_DATA_CLASS,
            recordData=json.dumps({"blockedTypes": ["ANY"]}),
            ttl=30,
            comments=MANAGED,
        )
        print(f"Added NO DATA for {name}")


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
