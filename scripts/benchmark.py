import sys, tempfile, time, statistics, json, platform
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engine import Store


def main():
    rows = [
        {
            "node_id": f"sensor-{i%4}",
            "src_host": f"10.15.0.{i//100+1}",
            "dst_host": f"10.16.0.{i%4+1}",
            "src_port": 30000 + i % 100,
            "dst_port": [22, 80, 3306, 6379][i % 4],
            "logtype": [4002, 3000, 8001, 17001][i % 4],
            "timestamp": 1768903200 + i % 100,
        }
        for i in range(10000)
    ]
    with tempfile.TemporaryDirectory() as tmp:
        store = Store(Path(tmp) / "bench.db")
        start = time.perf_counter()
        a = store.ingest(rows)
        elapsed = time.perf_counter() - start
        start = time.perf_counter()
        b = store.ingest(rows)
        replay = time.perf_counter() - start
        times = []
        for _ in range(20):
            start = time.perf_counter()
            d = store.dashboard()
            times.append((time.perf_counter() - start) * 1000)
        assert (
            a["accepted"] == 10000
            and b["duplicates"] == 10000
            and d["counts"]["events"] == 10000
            and len(d["incidents"]) == 100
        )
        print(
            json.dumps(
                {
                    "fixture": "10,000 synthetic events, four sensors, 100 source windows",
                    "python": platform.python_version(),
                    "unique_events": a["accepted"],
                    "ingestion_seconds": round(elapsed, 3),
                    "events_per_second": round(len(rows) / elapsed),
                    "duplicate_replays_suppressed": b["duplicates"],
                    "replay_seconds": round(replay, 3),
                    "incident_windows": len(d["incidents"]),
                    "dashboard_p95_ms": round(sorted(times)[18], 2),
                    "dashboard_p50_ms": round(statistics.median(times), 2),
                },
                indent=2,
            )
        )


if __name__ == "__main__":
    main()
