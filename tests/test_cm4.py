"""Exercise the controller tools against a temporary checkout without a Pi."""

import hashlib
import json
import lzma
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]


class ControllerTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.cm4 = self.root / "hardware/cm4"
        shutil.copytree(ROOT / "hardware/cm4", self.cm4)
        shutil.copy(ROOT / ".env.example", self.root)
        self.env = self.root / ".env"

    def invoke(self, script, *args, success=True):
        result = subprocess.run(
            [sys.executable, self.cm4 / script, *args],
            cwd=self.root,
            env={"PATH": str(self.root), "CM4_HOME_ASSISTANT_PASSWORD": "inherited"},
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode == 0, success, result.stderr)
        return result

    def test_passwords_are_private_and_stable(self):
        self.invoke("prepare-passwords.py")
        data = dotenv_values(self.env)
        passwords = {key: value for key, value in data.items() if key.endswith("_PASSWORD")}
        expected = {
            key for key in dotenv_values(self.root / ".env.example") if key.endswith("_PASSWORD")
        }
        self.assertEqual(set(passwords), expected)
        self.assertEqual(len(set(passwords.values())), len(passwords))
        for password in passwords.values():
            self.assertRegex(password, r"^[A-Za-z0-9]{12}$")
        self.env.chmod(0o644)
        self.invoke("prepare-passwords.py")
        self.assertEqual(self.env.stat().st_mode & 0o777, 0o600)
        self.assertEqual(data, dotenv_values(self.env))

    def test_preserve_existing_and_reject_duplicate_passwords(self):
        self.env.write_text("export CM4_PI_PASSWORD = 'keep me'\n")
        self.invoke("prepare-passwords.py")
        self.assertEqual(dotenv_values(self.env)["CM4_PI_PASSWORD"], "keep me")
        duplicate = self.env.read_text() + "CM4_PI_PASSWORD=duplicate\n"
        self.env.write_text(duplicate)
        self.invoke("prepare-passwords.py", success=False)
        self.assertEqual(self.env.read_text(), duplicate)

    def test_refuse_unsafe_credentials(self):
        self.env.symlink_to(self.root / ".env.example")
        self.invoke("prepare-passwords.py", success=False)
        self.invoke("playbook.py", "backup", success=False)
        self.env.unlink()
        self.env.touch()
        self.env.chmod(0o644)
        result = self.invoke("playbook.py", "backup", success=False)
        self.assertIn("chmod 600", result.stderr)

    def test_only_pass_playbook_credentials_as_literal_data(self):
        stub = self.root / "ansible-playbook"
        stub.write_text(
            "#!/bin/sh\n"
            'echo "$@"\n'
            'echo "$CM4_BACKUP_PASSWORD/$CM4_HOME_ASSISTANT_PASSWORD/$CF_DNS_API_TOKEN"\n'
        )
        stub.chmod(0o700)
        self.env.write_text(
            "CM4_BACKUP_PASSWORD=$(echo unsafe > marker)\n"
            "CF_DNS_API_TOKEN=demo\n"
            "PATH=/nonexistent\n"
        )
        self.env.chmod(0o600)
        result = self.invoke("playbook.py", "backup", "--check")
        self.assertIn("-K ansible/playbooks/backup.yml --check", result.stdout)
        self.assertIn("$(echo unsafe > marker)//", result.stdout)
        self.assertFalse((self.root / "marker").exists())
        result = self.invoke("playbook.py", "site", "--list-hosts")
        self.assertNotIn("-K", result.stdout)
        self.assertIn("//demo", result.stdout)

    def test_check_both_image_hashes_before_publishing(self):
        cache = self.root / ".artifacts/cm4"
        cache.mkdir(parents=True)
        archive = cache / "test.img.xz"
        raw = b"example image"
        archive.write_bytes(lzma.compress(raw))
        entry = {"url": "https://example.invalid/test.img.xz"}
        for prefix, data in [("image_download", archive.read_bytes()), ("extract", raw)]:
            entry[prefix + "_size"] = len(data)
            entry[prefix + "_sha256"] = hashlib.sha256(data).hexdigest()
        manifest = cache / "cm4.rpi-imager-manifest"
        for key in ["image_download_sha256", "extract_sha256", None]:
            with self.subTest(bad_hash=key):
                record = {**entry, key: "0" * 64} if key else entry
                (self.cm4 / "imager.json").write_text(json.dumps({"os_list": [record]}))
                self.invoke("prepare-image.py", success=key is None)
                self.assertEqual(manifest.exists(), key is None)
        self.assertEqual(
            json.loads(manifest.read_text())["os_list"][0]["url"], archive.resolve().as_uri()
        )
