import unittest, urllib.error, json
from http_helpers import Workstation
from scripts.live_lab import lab
from collector import tail_once


class HTTPTests(unittest.TestCase):
    def test_real_loopback_and_replay(self):
        with Workstation() as ws:
            log = ws.folder / "lab.jsonl"
            lab(log)
            self.assertEqual(
                tail_once(
                    log, ws.folder / "checkpoint.json", ws.url("/api/ingest"), ws.token
                ),
                10,
            )
            self.assertEqual(
                tail_once(
                    log, ws.folder / "checkpoint.json", ws.url("/api/ingest"), ws.token
                ),
                0,
            )
            rows = ws.request("/api/dashboard")
            self.assertEqual(rows["counts"]["events"], 10)
            self.assertEqual(rows["counts"]["sensors"], 2)
            replay = ws.request(
                "/api/ingest",
                {"events": [json.loads(x) for x in log.read_text().splitlines()]},
                {"Authorization": "Bearer " + ws.token},
            )
            self.assertEqual(replay["duplicates"], 10)
            ws.request(
                "/api/status",
                {"id": rows["incidents"][0]["id"], "status": "acknowledged"},
            )
            self.assertEqual(
                ws.request("/api/dashboard")["incidents"][0]["status"], "acknowledged"
            )

    def test_ingest_auth(self):
        with Workstation() as ws:
            with self.assertRaises(urllib.error.HTTPError) as e:
                ws.request("/api/ingest", {"events": []})
            self.assertEqual(e.exception.code, 401)
