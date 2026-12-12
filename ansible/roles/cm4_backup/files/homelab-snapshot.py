#!/usr/bin/python3
"""Collect CM4 application state and validate isolated restores."""

import base64
import hashlib
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tarfile
import time
from contextlib import closing
from pathlib import Path

DB = Path("opt/dockhand/data/db/dockhand.db")
VOLUMES = Path("var/lib/docker/volumes")
TORR = VOLUMES / "homelab-apps_torrserver/_data"
JACKETT = VOLUMES / "homelab-apps_jackett/_data"


def agent(command, **arguments):
    request = json.dumps({"execute": command, "arguments": arguments})
    result = subprocess.check_output(
        ["virsh", "-c", "qemu:///system", "qemu-agent-command", "haos", request],
        timeout=40,
    )
    return json.loads(result)["return"]


def ha(*args):
    job = agent(
        "guest-exec",
        path="/usr/bin/ha",
        arg=["backups", *args, "--no-progress", "--raw-json"],
        **{"capture-output": True},
    )
    for _ in range(1800):
        time.sleep(1)
        status = agent("guest-exec-status", pid=job["pid"])
        if status["exited"]:
            if status.get("exitcode") != 0:
                raise RuntimeError(f"Home Assistant backups {args[0]} failed")
            response = json.loads(base64.b64decode(status["out-data"]))
            if response["result"] != "ok":
                raise RuntimeError("Home Assistant backup command failed")
            return response.get("data")
    raise TimeoutError("Home Assistant backup exceeded 30 minutes")


def archive_check(path):
    with tarfile.open(path) as archive:
        members = {entry.name.removeprefix("./"): entry for entry in archive}
        meta = json.load(archive.extractfile(members["backup.json"]))
        if meta["type"] != "full" or not members["homeassistant.tar.gz"].size:
            raise RuntimeError("Missing Home Assistant Core data")
        return meta["slug"]


def export_guest(path):
    slug = ha("new", "--name", "CM4 nightly " + time.strftime("%Y-%m-%d %H:%M:%S"))["slug"]
    if not re.fullmatch("[a-zA-Z0-9_-]+", slug):
        raise ValueError("Unexpected Home Assistant backup ID")
    # Only remove the temporary archive created by this invocation.
    try:
        size = ha("info", slug)["size_bytes"]
        handle = agent("guest-file-open", path=f"/mnt/data/supervisor/backup/{slug}.tar", mode="rb")
        try:
            with path.open("xb") as output:
                while True:
                    part = agent("guest-file-read", handle=handle, count=1024 * 1024)
                    if part["count"]:
                        output.write(base64.b64decode(part["buf-b64"], validate=True))
                    if part["eof"] or not part["count"]:
                        break
        finally:
            agent("guest-file-close", handle=handle)
        if path.stat().st_size != size or archive_check(path) != slug:
            raise ValueError("Home Assistant archive verification failed")
    finally:
        ha("remove", slug)


def database_copy(target):
    source = Path("/") / DB
    with (
        closing(sqlite3.connect(f"file:{source}?mode=ro", uri=True)) as live,
        closing(sqlite3.connect(target)) as copy,
    ):
        live.backup(copy)
    owner = source.stat()
    os.chown(target, owner.st_uid, owner.st_gid)
    shutil.copymode(source, target)


def digest(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").digest()


def collect(root):
    root.mkdir(mode=0o700)
    export_guest(root / "haos.tar")
    # Preserve host ownership for files consumed by non-root containers.
    sources = [
        "opt/homelab-edge",
        "opt/dockhand/compose.yaml",
        "opt/dockhand/data/.encryption_key",
        "opt/dockhand/data/stacks",
        str(TORR),
        str(JACKETT),
    ]
    subprocess.run(["cp", "-a", "--parents", *sources, str(root)], cwd="/", check=True)
    # A changing BoltDB file needs a fresh copy. Never stop the running service.
    for attempt in range(4):
        if attempt:
            subprocess.run(["cp", "-a", f"/{TORR}/.", str(root / TORR)], check=True)
        if all(
            digest(root / TORR / name) == digest(Path("/") / TORR / name)
            for name in ("config.db", "settings.json")
        ):
            break
    else:
        raise RuntimeError("TorrServer configuration changed during snapshot")
    (root / DB.parent).mkdir()
    shutil.copystat(Path("/") / DB.parent, root / DB.parent)
    owner = (Path("/") / DB.parent).stat()
    os.chown(root / DB.parent, owner.st_uid, owner.st_gid)
    database_copy(root / DB)


def verify(root):
    for name in (
        "haos.tar",
        DB,
        "opt/dockhand/data/.encryption_key",
        "opt/dockhand/compose.yaml",
        "opt/homelab-edge/technitium/auth.config",
        "opt/homelab-edge/technitium/dns.config",
        "opt/homelab-edge/technitium-password",
        "opt/homelab-edge/cloudflare-dns-token",
        "opt/homelab-edge/acme/production.json",
        TORR / "config.db",
        TORR / "settings.json",
        JACKETT / "Jackett/ServerConfig.json",
    ):
        path = root / name
        if path.is_symlink() or not path.is_file() or not path.stat().st_size:
            raise RuntimeError(f"Missing backup data: {name}")
        if path.suffix == ".json":
            json.loads(path.read_bytes().decode("utf-8-sig"))
    archive_check(root / "haos.tar")
    uri = (root / DB).resolve().as_uri() + "?mode=ro&immutable=1"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise RuntimeError("Dockhand database integrity check failed")
    print("Home Assistant, Dockhand, DNS, HTTPS and media data verified", flush=True)


if __name__ == "__main__":
    os.umask(0o077)
    operation, destination = sys.argv[1:]
    if operation == "collect":
        collect(Path(destination))
    elif operation != "verify":
        raise ValueError("Expected collect or verify")
    verify(Path(destination))
