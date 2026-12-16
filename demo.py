"""Synthetic private-address lab traffic; never attributed to real attackers."""

import datetime as dt


def demo():
    base = dt.datetime(2026, 1, 20, 10, 0, tzinfo=dt.timezone.utc).timestamp()
    rows = []
    for case, (src, num, spread) in enumerate(
        [
            ("10.8.14.27", 18, 3),
            ("10.8.14.38", 9, 2),
            ("10.8.17.9", 4, 1),
            ("10.8.20.11", 2, 1),
            ("10.8.20.21", 1, 1),
            ("10.8.21.10", 12, 3),
            ("10.8.14.27", 7, 2),
        ]
    ):
        for i in range(num):
            n = i % spread
            rows.append(
                {
                    "node_id": ["dmz-canary", "office-canary", "server-canary"][n],
                    "src_host": src,
                    "dst_host": f"10.9.{n+1}.10",
                    "src_port": 42000 + i,
                    "dst_port": [22, 80, 3306][n],
                    "logtype": [4002, 3000, 8001][n],
                    "timestamp": base + case * 600 + i * 8,
                }
            )
    return rows
