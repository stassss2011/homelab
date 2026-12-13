"""Exercise service records without accessing the resolver or downloading an app."""

import io
import json
import runpy
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

SCRIPT = Path(__file__).resolve().parents[1] / "ansible/roles/edge_services/files/docker-dns.py"
DNS = runpy.run_path(str(SCRIPT))
ZONE = "home.example"
HOST = f"ha.{ZONE}"
ADDRESS = "192.0.2.3"
APP = {
    "name": "NO DATA",
    "dnsApps": [{"classPath": "NoData.App", "isAppRecordRequestHandler": True}],
}


class ServiceDiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.records = []
        self.api = Mock(side_effect=self.reply)
        scope = DNS["sync_records"].__globals__
        context = patch.dict(scope, api=self.api, urlopen=Mock(side_effect=AssertionError))
        context.start()
        self.addCleanup(context.stop)

    def reply(self, path, token, **params):
        if path == "zones/records/get":
            return {"response": {"records": self.records}}
        if path == "apps/list":
            return {"response": {"apps": [APP]}}
        if path == "zones/records/add":
            self.assertEqual(params["domain"], HOST)
            self.records.append(
                {
                    "name": HOST,
                    "type": params["type"],
                    "rData": params,
                    "comments": params["comments"],
                }
            )
        elif path == "zones/records/delete":
            self.records = [
                r
                for r in self.records
                if (r["name"], r["type"]) != (params["domain"], params["type"])
            ]
        else:
            self.fail(f"Unexpected API call {path}")

    def sync(self, *names):
        DNS["sync_records"]("test", ZONE, ADDRESS, set(names))

    def test_managed_records_follow_service_lifecycle(self):
        self.sync(HOST)
        address, app = self.records
        self.assertEqual(address["rData"]["ipAddress"], ADDRESS)
        self.assertEqual(app["type"], "APP")
        self.assertEqual(app["rData"]["classPath"], "NoData.App")
        self.assertEqual(json.loads(app["rData"]["recordData"]), {"blockedTypes": ["ANY"]})
        self.api.reset_mock()
        self.sync(HOST)
        self.assertEqual(
            [c.args[0] for c in self.api.call_args_list], ["zones/records/get", "apps/list"]
        )
        self.sync()
        self.assertEqual(self.records, [])

    def test_backfill_existing_records_and_preserve_manual_overrides(self):
        self.sync(HOST)
        self.records.pop()
        self.sync(HOST)
        self.assertEqual(len(self.records), 2)
        for record in self.records:
            record["comments"] = "manual"
        self.sync(HOST)
        self.sync()
        self.assertEqual(len(self.records), 2)

    def test_reject_unverified_app(self):
        self.api.side_effect = None
        self.api.return_value = {"response": {"apps": []}}
        with patch.dict(
            DNS["ensure_no_data"].__globals__, urlopen=lambda *a, **kw: io.BytesIO(b"bad")
        ):
            with self.assertRaisesRegex(RuntimeError, "checksum mismatch"):
                DNS["ensure_no_data"]("test")
        self.api.assert_called_once_with("apps/list", "test")
