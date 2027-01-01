"""Fill missing CM4 passwords in the private local .env before first boot."""

import re
import secrets
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
KEYS = (
    "CM4_PI_PASSWORD",
    "CM4_HOME_ASSISTANT_PASSWORD",
    "CM4_DOCKHAND_ADMIN_PASSWORD",
    "CM4_TECHNITIUM_ADMIN_PASSWORD",
    "CM4_QBITTORRENT_PASSWORD",
    "CM4_BACKUP_PASSWORD",
)
# Avoid ambiguous characters when typing at the Pi console.
ALPHABET = "abcdefghijkmnopqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def main():
    path = ROOT / ".env"
    if path.is_symlink():
        raise SystemExit("Refusing to replace a symlinked .env.")
    source = path if path.exists() else ROOT / ".env.example"
    content = source.read_bytes().decode()
    missing = []
    for key in KEYS:
        pattern = re.compile(rf"^[ \t]*(?:export[ \t]+)?{key}[ \t]*=([^\r\n]*)", re.M)
        matches = pattern.findall(content)
        if len(matches) > 1:
            raise SystemExit(f"Resolve duplicate {key} entries in .env first.")
        if matches and matches[0].strip() not in ("", "''", '""'):
            continue
        password = "".join(secrets.choice(ALPHABET) for _ in range(12))
        assignment = f"{key}={password}"
        if matches:
            content = pattern.sub(assignment, content)
        else:
            missing.append(assignment)

    if missing:
        content += "\n\n# Production CM4\n" + "\n".join(missing) + "\n"
    if path.exists() and content.encode() == path.read_bytes():
        path.chmod(0o600)
        print("CM4 passwords already configured. No values changed.")
        return

    # Replace atomically and keep the temporary copy private and ignored.
    cache = ROOT / ".artifacts"
    cache.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=cache) as directory:
        temp = Path(directory) / ".env"
        temp.write_bytes(content.encode())
        temp.chmod(0o600)
        temp.replace(path)
    print("Prepared CM4 passwords in .env. Existing values were preserved.")


if __name__ == "__main__":
    main()
