#!/usr/bin/env python3
import base64
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

REPOSITORY = "homelab"
OWNER = "stassss2011"


def base64url(value):
    return base64.urlsafe_b64encode(value).rstrip(b"=")


def github_json(jwt, path, payload=None):
    request = Request(
        "https://api.github.com" + path,
        data=json.dumps(payload).encode() if payload is not None else None,
        headers={
            "Accept": "application/vnd.github+json",
            "Content-Type": "application/json",
            "X-GitHub-Api-Version": "2026-03-10",
        },
    )
    request.add_unredirected_header("Authorization", f"Bearer {jwt}")
    try:
        with urlopen(request, timeout=15) as response:
            return json.load(response)
    except HTTPError as error:
        raise SystemExit(f"GitHub App request {path} failed with HTTP {error.code}") from None
    except URLError as error:
        raise SystemExit(f"GitHub App request {path} failed: {error.reason}") from None


def installation_token(client_id, key_file):
    now = int(time.time())
    claims = json.dumps({"iat": now - 60, "exp": now + 300, "iss": client_id}).encode()
    message = base64url(b'{"alg":"RS256","typ":"JWT"}') + b"." + base64url(claims)
    signature = subprocess.run(
        ["openssl", "dgst", "-sha256", "-sign", key_file, "-passin", "pass:"],
        input=message,
        stdout=subprocess.PIPE,
        check=True,
    ).stdout
    jwt = (message + b"." + base64url(signature)).decode("ascii")
    installation = github_json(jwt, f"/repos/{OWNER}/{REPOSITORY}/installation")
    installation_id = installation["id"]
    if type(installation_id) is not int or installation_id <= 0:
        raise SystemExit("GitHub returned an invalid installation ID")
    response = github_json(
        jwt, f"/app/installations/{installation_id}/access_tokens", {"repositories": [REPOSITORY]}
    )
    token = response.get("token")
    if not isinstance(token, str) or not token:
        raise SystemExit("GitHub did not return an installation token")
    return token


if __name__ == "__main__":
    token = installation_token(
        os.environ["RENOVATE_APP_CLIENT_ID"], os.environ["RENOVATE_APP_KEY_FILE"]
    )
    compose_file = Path(__file__).resolve().with_name("compose.yaml")
    branch = os.environ.get("RENOVATE_BASE_BRANCH") or "main"
    os.execvpe(
        "docker",
        [
            "docker",
            "compose",
            "--env-file",
            os.devnull,
            "--project-name",
            "homelab-renovate",
            "-f",
            str(compose_file),
            "run",
            "--rm",
            "renovate",
            *sys.argv[1:],
        ],
        dict(os.environ, RENOVATE_TOKEN=token, RENOVATE_BASE_BRANCH_PATTERNS=json.dumps([branch])),
    )
