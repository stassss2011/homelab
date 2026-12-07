#!/usr/bin/python3
"""Publish local IPv4 records for exact Traefik Host rules."""

import fcntl
import ipaddress
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile


def router_hostnames(domain):
    container_ids = subprocess.check_output(
        ['/usr/bin/docker', 'container', 'ls', '--quiet', '--filter', 'label=traefik.enable=true'],
        text=True,
    ).splitlines()
    if not container_ids:
        return set()

    all_labels = subprocess.check_output(
        ['/usr/bin/docker', 'container', 'inspect', '--format', '{{json .Config.Labels}}', *container_ids],
        text=True,
    ).splitlines()
    router_key = re.compile(r'traefik\.http\.routers\.[^.]+\.rule', re.IGNORECASE)
    label = r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?'
    host_rule = re.compile(rf'Host\(`({label}\.{re.escape(domain)})`\)', re.IGNORECASE)
    names = set()
    for container_labels in all_labels:
        for key, value in json.loads(container_labels).items():
            if router_key.fullmatch(key) and (host := host_rule.fullmatch(value)):
                names.add(host.group(1).lower())
    return names


def main(domain, address, output_path):
    address = ipaddress.IPv4Address(address)
    output = Path(output_path)
    # Only the final file belongs in the directory watched by Pi-hole.
    with (output.parent.parent / '.docker-dns.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        entries = ''.join(f'{address} {host}\n' for host in sorted(router_hostnames(domain)))
        if output.exists() and output.read_text() == entries:
            return

        with tempfile.NamedTemporaryFile(mode='w', dir=output.parent.parent, delete=False) as temporary:
            temporary_path = Path(temporary.name)
            os.fchmod(temporary.fileno(), 0o644)
            temporary.write(entries)
        try:
            temporary_path.replace(output)
        finally:
            temporary_path.unlink(missing_ok=True)
        print('changed')


if __name__ == '__main__':
    main(*sys.argv[1:])
