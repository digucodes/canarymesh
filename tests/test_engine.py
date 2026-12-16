import tempfile, unittest
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from engine import Store, normalize
from demo import demo


class MeshTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "events.db"
        self.store = Store(self.path)

    def tearDown(self):
        self.tmp.cleanup()

    def test_ingest_dedup(self):
        rows = demo()
        self.assertEqual(self.store.ingest(rows)["accepted"], len(rows))
        r = self.store.ingest(rows)
        self.assertEqual(r["duplicates"], len(rows))
        self.assertEqual(r["accepted"], 0)
        self.assertEqual(self.store.dashboard()["counts"]["events"], len(rows))

    def test_redaction(self):
        row = dict(demo()[0], logdata={"PASSWORD": "fake-secret", "USERNAME": "test"})
        self.store.ingest([row])
        self.assertNotIn("fake-secret", str(self.store.dashboard()))
        self.assertEqual(normalize(row), normalize(demo()[0]))

    def test_reject_malformed(self):
        r = self.store.ingest(
            [
                demo()[0],
                None,
                dict(demo()[1], src_host="invalid"),
                dict(demo()[2], dst_port=70000),
            ]
        )
        self.assertEqual((r["accepted"], r["rejected"]), (1, 3))

    def test_late_arrival(self):
        rows = demo()[:18]
        self.store.ingest(rows[9:])
        initial = self.store.cases()[0]["id"]
        self.store.ingest(rows[:9])
        case = self.store.cases()[0]
        self.assertEqual(case["id"], initial)
        self.assertEqual(case["count"], 18)
        self.assertEqual(case["sensor_count"], 3)

    def test_persist_triage(self):
        self.store.ingest(demo())
        c = self.store.cases()[0]
        self.store.status(c["id"], "resolved")
        self.assertEqual(
            next(x for x in Store(self.path).cases() if x["id"] == c["id"])["status"],
            "resolved",
        )

    def test_concurrent_ingest(self):
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(lambda _: self.store.ingest(demo()), range(4)))
        self.assertEqual(sum(x["accepted"] for x in results), len(demo()))

    def test_service_by_logtype(self):
        self.assertEqual(
            normalize(dict(demo()[0], dst_port=49203, logtype=3000))["service"], "HTTP"
        )

    def test_utc(self):
        a = normalize(dict(demo()[0], utc_time="2026-01-20T10:00:00Z"))
        b = normalize(dict(demo()[0], utc_time="2026-01-20T15:30:00+05:30"))
        self.assertEqual(a["id"], b["id"])

    def test_case_stability(self):
        self.store.ingest(list(reversed(demo())))
        self.assertEqual(len(self.store.cases()), 7)
        self.assertEqual(self.store.cases()[0]["severity"], "critical")

    def test_invalid_status(self):
        with self.assertRaises(ValueError):
            self.store.status("unknown", "resolved")
