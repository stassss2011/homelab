"""Run a CM4 playbook with only the project credentials it uses."""

import argparse
import os
import subprocess
from pathlib import Path

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[2]
PREFLIGHT = {
    "CM4_DOCKHAND_ADMIN_PASSWORD",
    "CM4_TECHNITIUM_ADMIN_PASSWORD",
    "ACME_EMAIL",
    "CF_DNS_API_TOKEN",
}
INFRASTRUCTURE = PREFLIGHT | {"HOMEPAGE_HA_TOKEN"}
RENOVATE = {"RENOVATE_APP_CLIENT_ID", "RENOVATE_APP_KEY_FILE"}
CREDENTIALS = {
    "preflight": PREFLIGHT,
    "network": set(),
    "infrastructure": INFRASTRUCTURE,
    "haos": set(),
    "renovate": RENOVATE,
    "site": INFRASTRUCTURE | RENOVATE,
    "fan": set(),
    "backup": {"CM4_BACKUP_PASSWORD"},
}


def environment(playbook):
    path = ROOT / ".env"
    allowed = CREDENTIALS[playbook]
    # Drop unrelated credentials even if the caller exported them earlier.
    private = set().union(*CREDENTIALS.values(), {"CM4_PI_PASSWORD", "CM4_HOME_ASSISTANT_PASSWORD"})
    env = {k: v for k, v in os.environ.items() if k not in private or k in allowed}
    if allowed and (path.exists() or path.is_symlink()):
        if path.is_symlink() or not path.is_file() or path.stat().st_mode & 0o077:
            raise SystemExit("Use a regular, private .env file (chmod 600 .env).")
        values = dotenv_values(path, interpolate=False)
        for key in allowed & values.keys():
            env[key] = values[key] or ""
    return env


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("playbook", choices=CREDENTIALS)
    parser.add_argument(
        "options", nargs=argparse.REMAINDER, help="Additional ansible-playbook flags"
    )
    args = parser.parse_args()
    command = ["ansible-playbook", "-i", "ansible/inventories/production/cm4.yml"]
    if not {"--syntax-check", "--list-hosts", "--list-tasks", "--list-tags"}.intersection(
        args.options
    ):
        command.append("-K")
    command.extend([f"ansible/playbooks/{args.playbook}.yml", *args.options])
    return subprocess.run(command, cwd=ROOT, env=environment(args.playbook), check=False).returncode


if __name__ == "__main__":
    raise SystemExit(main())
