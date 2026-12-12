"""Check restores against throwaway files without a guest, root or cloud access."""

import io
import runpy
import sqlite3
import tarfile
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "ansible/roles/cm4_backup/files/homelab-snapshot.py"
snapshot = runpy.run_path(str(SCRIPT))


class RestoreTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.database = self.root / snapshot["DB"]
        self.database.parent.mkdir(parents=True)
        with closing(sqlite3.connect(self.database)) as db:
            db.execute("CREATE TABLE settings (name TEXT)")
        with tarfile.open(self.root / "haos.tar", "w") as archive:
            for name, data in [
                ("backup.json", b'{"type":"full","slug":"test"}'),
                ("homeassistant.tar.gz", b"test"),
            ]:
                member = tarfile.TarInfo(name)
                member.size = len(data)
                archive.addfile(member, io.BytesIO(data))
        for name in (
            "opt/dockhand/data/.encryption_key",
            "opt/dockhand/compose.yaml",
            "opt/homelab-edge/technitium/auth.config",
            "opt/homelab-edge/technitium/dns.config",
            "opt/homelab-edge/technitium-password",
            "opt/homelab-edge/cloudflare-dns-token",
            "opt/homelab-edge/acme/production.json",
            snapshot["TORR"] / "config.db",
            snapshot["TORR"] / "settings.json",
            snapshot["JACKETT"] / "Jackett/ServerConfig.json",
        ):
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("{}")

    def test_missing_database_is_never_created_by_verification(self):
        snapshot["verify"](self.root)
        self.database.unlink()
        with self.assertRaisesRegex(RuntimeError, "dockhand.db"):
            snapshot["verify"](self.root)
        self.assertFalse(self.database.exists())

    def test_empty_database_is_rejected(self):
        self.database.write_bytes(b"")
        with self.assertRaisesRegex(RuntimeError, "dockhand.db"):
            snapshot["verify"](self.root)
