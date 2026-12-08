#!/usr/bin/env python3
"""Mirror the lab's existing DNS discovery into a Technitium forwarding zone."""

import json
from pathlib import Path
import secrets
from time import sleep
from urllib.parse import urlencode
from urllib.request import Request, urlopen


DOMAIN = 'olenitut.pp.ua'
MANAGED = 'homelab lab discovery'
TOKEN_FILE = Path('/token/homepage')


def api(path, token=None, **params):
    headers = {'Authorization': f'Bearer {token}'} if token else {}
    request = Request(f'http://technitium:5380/api/{path}', urlencode(params).encode(), headers)
    with urlopen(request, timeout=5) as response:
        data = json.load(response)
    if data['status'] != 'ok':
        raise RuntimeError(f"{path}: {data.get('errorMessage', data['status'])}")
    return data


def initialize(token):
    zones = api('zones/list', token)['response']['zones']
    zone = next((zone for zone in zones if zone['name'] == DOMAIN), None)
    if zone is None:
        api('zones/create', token, zone=DOMAIN, type='Forwarder', forwarder='this-server')
    elif zone['type'] != 'Forwarder':
        raise RuntimeError(f'{DOMAIN} must forward queries for records without local overrides')

    if not TOKEN_FILE.is_file():
        user = 'homepage'
        password = secrets.token_urlsafe(32)
        users = api('admin/users/list', token)['response']['users']
        if any(item['username'] == user for item in users):
            api('admin/users/delete', token, user=user)
        api('admin/users/create', token, user=user, **{'pass': password})
        api('admin/permissions/set', token, section='Dashboard', userPermissions=f'{user}|true|false|false')
        key = api('user/createToken', user=user, tokenName='Homepage', **{'pass': password})['token']
        pending = TOKEN_FILE.with_suffix('.new')
        pending.write_text(key)
        pending.chmod(0o400)
        pending.replace(TOKEN_FILE)


def reconcile(token):
    desired = set()
    for filename in ('docker.hosts', 'haos.hosts'):
        for line in (Path('/records') / filename).read_text().splitlines():
            address, name = line.split()
            desired.add((name, address))

    records = api('zones/records/get', token, zone=DOMAIN, domain=DOMAIN, listZone='true')['response']['records']
    current = {(record['name'], record['rData']['ipAddress']): record for record in records if record['type'] == 'A'}
    managed = {key for key, record in current.items() if record.get('comments') == MANAGED}

    for name, address in sorted(desired - current.keys()):
        api('zones/records/add', token, zone=DOMAIN, domain=name, type='A', ipAddress=address, ttl=10, comments=MANAGED)
        print(f'Added {name} {address}')
    for name, address in sorted(managed - desired):
        api('zones/records/delete', token, zone=DOMAIN, domain=name, type='A', ipAddress=address)
        print(f'Removed {name} {address}')


def main():
    password = Path('/run/secrets/admin_password').read_text().strip()
    token = api('user/login', user='admin', **{'pass': password})['token']
    initialize(token)
    while True:
        reconcile(token)
        sleep(5)


if __name__ == '__main__':
    main()
