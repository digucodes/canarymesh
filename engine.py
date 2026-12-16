"""Durable event ingestion and deterministic five-minute correlation.

Canonical fingerprints exclude credential values; raw logdata is never stored.
SQLite WAL makes imports idempotent and durable across restarts.
"""

import datetime as dt
import hashlib
import ipaddress
import json
import re
import sqlite3
import time
from pathlib import Path

WINDOW = 300
SERVICES = {
    21: "FTP",
    22: "SSH",
    23: "TELNET",
    80: "HTTP",
    443: "HTTPS",
    2222: "SSH",
    3306: "MYSQL",
    3389: "RDP",
    6379: "REDIS",
    8080: "HTTP",
    8081: "HTTP",
    8082: "HTTP",
    8083: "HTTP",
}
IDENTIFIER = re.compile(r"^[A-Za-z0-9_.-]{1,80}$")


def timestamp(value):
    if isinstance(value, (float, int)) and not isinstance(value, bool):
        t = float(value)
    elif isinstance(value, str):
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
        t = parsed.replace(tzinfo=parsed.tzinfo or dt.timezone.utc).timestamp()
    else:
        raise ValueError("Invalid timestamp")
    if not 0 <= t <= 4102444800:
        raise ValueError("Timestamp out of supported range")
    return int(t * 1000)


def normalize(raw):
    if not isinstance(raw, dict):
        raise ValueError("Event must be an object")
    node = raw["node_id"]
    if not isinstance(node, str) or not IDENTIFIER.fullmatch(node):
        raise ValueError("Invalid node ID")
    source = str(ipaddress.ip_address(raw["src_host"]))
    dest = str(ipaddress.ip_address(raw["dst_host"]))
    port = raw["dst_port"]
    sport = raw.get("src_port", 0)
    typ = raw["logtype"]
    if (
        any(type(i) is not int for i in (port, sport, typ))
        or not all(0 <= p <= 65535 for p in (port, sport))
        or not 0 <= typ <= 999999
    ):
        raise ValueError("Invalid port or log type")
    ts = timestamp(raw.get("utc_time") or raw.get("local_time") or raw.get("timestamp"))
    service = {
        2: "FTP",
        3: "HTTP",
        4: "SSH",
        6: "TELNET",
        7: "HTTP-PROXY",
        8: "MYSQL",
        9: "MSSQL",
        14: "RDP",
        17: "REDIS",
    }.get(typ // 1000, SERVICES.get(port, "OTHER"))
    # OpenCanary event types are kept as evidence, but unknown types are not
    # interpreted as authentication failures. No usernames/passwords/payloads.
    data = {
        "ts": ts,
        "sensor": node,
        "source": source,
        "destination": dest,
        "sport": sport,
        "port": port,
        "service": service,
        "logtype": typ,
    }
    data["id"] = hashlib.sha256(
        json.dumps(data, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    return data


def connection(path):
    con = sqlite3.connect(path, timeout=8)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    con.execute("PRAGMA busy_timeout=8000")
    return con


class Store:
    def __init__(self, path):
        self.path = str(path)
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with connection(self.path) as con:
            con.execute("PRAGMA journal_mode=WAL")
            con.executescript(
                """
            CREATE TABLE IF NOT EXISTS events(id TEXT PRIMARY KEY, ts INTEGER NOT NULL, sensor TEXT NOT NULL, source TEXT NOT NULL,destination TEXT NOT NULL,sport INTEGER NOT NULL,port INTEGER NOT NULL,service TEXT NOT NULL,logtype INTEGER NOT NULL,origin TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS events_time ON events(ts DESC);
            CREATE INDEX IF NOT EXISTS events_source_bucket ON events(source,ts);
            CREATE TABLE IF NOT EXISTS sensors(node TEXT PRIMARY KEY,last_seen INTEGER NOT NULL,received INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS cases(id TEXT PRIMARY KEY,status TEXT NOT NULL CHECK(status IN ('open','acknowledged','resolved')),updated INTEGER NOT NULL);
            """
            )

    def ingest(self, rows, origin="import"):
        if not isinstance(rows, list) or len(rows) > 15000:
            raise ValueError("Expected up to 15,000 events per batch")
        if origin not in ("import", "live", "demo"):
            raise ValueError("Invalid origin")
        accepted = 0
        valid = 0
        rejected = []
        with connection(self.path) as con:
            for i, raw in enumerate(rows):
                try:
                    e = normalize(raw)
                except (ValueError, KeyError, TypeError, OverflowError) as err:
                    if len(rejected) < 50:
                        rejected.append({"index": i, "reason": str(err)})
                    continue
                valid += 1
                cursor = con.execute(
                    "INSERT OR IGNORE INTO events VALUES (?,?,?,?,?,?,?,?,?,?)",
                    (
                        e["id"],
                        e["ts"],
                        e["sensor"],
                        e["source"],
                        e["destination"],
                        e["sport"],
                        e["port"],
                        e["service"],
                        e["logtype"],
                        origin,
                    ),
                )
                if cursor.rowcount:
                    accepted += 1
                    con.execute(
                        "INSERT INTO sensors VALUES (?,?,?) ON CONFLICT(node) DO UPDATE SET last_seen=max(last_seen,excluded.last_seen),received=max(received,excluded.received)",
                        (e["sensor"], e["ts"], int(time.time() * 1000)),
                    )
            # count malformed rows separately from duplicate rows, even above error sample cap
        return {
            "received": len(rows),
            "accepted": accepted,
            "duplicates": valid - accepted,
            "rejected": len(rows) - valid,
            "errors": rejected,
        }

    def status(self, case, status):
        if (
            not isinstance(case, str)
            or not re.fullmatch("[0-9a-f]{20}", case)
            or status not in ("open", "acknowledged", "resolved")
        ):
            raise ValueError("Invalid case or status")
        if case not in {c["id"] for c in self.cases(limit=1000)}:
            raise ValueError("Unknown incident or outside recent 1,000")
        with connection(self.path) as con:
            con.execute(
                "INSERT INTO cases VALUES (?,?,?) ON CONFLICT(id) DO UPDATE SET status=excluded.status,updated=excluded.updated",
                (case, status, int(time.time() * 1000)),
            )

    def cases(self, limit=200):
        with connection(self.path) as con:
            rows = con.execute(
                """SELECT source, CAST(ts/300000 AS INTEGER) AS bucket, COUNT(*) AS count,
                COUNT(DISTINCT sensor) AS sensor_count,COUNT(DISTINCT service) AS service_count,
                MIN(ts) AS first_seen,MAX(ts) AS last_seen,GROUP_CONCAT(DISTINCT service) AS services,GROUP_CONCAT(DISTINCT sensor) AS sensors
                FROM events GROUP BY source,bucket ORDER BY last_seen DESC, source LIMIT ?""",
                (limit,),
            ).fetchall()
            statuses = {
                r["id"]: r["status"] for r in con.execute("SELECT id,status FROM cases")
            }
        out = []
        for r in rows:
            row = dict(r)
            components = {
                "volume": min(35, row["count"] * 4),
                "sensor_spread": min(35, (row["sensor_count"] - 1) * 20),
                "service_spread": min(30, (row["service_count"] - 1) * 15),
            }
            score = min(100, sum(components.values()))
            ident = hashlib.sha256(
                f"{row['source']}:{row['bucket']}".encode()
            ).hexdigest()[:20]
            row.update(
                {
                    "id": ident,
                    "score": score,
                    "severity": (
                        "critical"
                        if score >= 80
                        else (
                            "high"
                            if score >= 55
                            else "medium" if score >= 25 else "low"
                        )
                    ),
                    "status": statuses.get(ident, "open"),
                    "score_components": components,
                    "sensors": row["sensors"].split(","),
                    "services": row["services"].split(","),
                }
            )
            out.append(row)
        return sorted(
            out, key=lambda x: (x["score"], x["last_seen"], x["id"]), reverse=True
        )

    def dashboard(self):
        with connection(self.path) as con:
            counts = dict(
                con.execute(
                    "SELECT COUNT(*) events, COUNT(DISTINCT source) sources, COUNT(DISTINCT sensor) sensors FROM events"
                ).fetchone()
            )
            sensors = [
                dict(r) for r in con.execute("SELECT * FROM sensors ORDER BY node")
            ]
            latest = [
                dict(r)
                for r in con.execute(
                    "SELECT * FROM events ORDER BY ts DESC,id LIMIT 100"
                )
            ]
            types = [
                dict(r)
                for r in con.execute(
                    "SELECT service,COUNT(*) count FROM events GROUP BY service ORDER BY count DESC"
                )
            ]
            origins = [
                dict(r)
                for r in con.execute(
                    "SELECT origin,COUNT(*) count FROM events GROUP BY origin"
                )
            ]
            buckets = [
                dict(r)
                for r in con.execute(
                    "SELECT CAST(ts/300000 AS INTEGER)*300000 ts,COUNT(*) count FROM events GROUP BY 1 ORDER BY 1 DESC LIMIT 36"
                )
            ][::-1]
        return {
            "counts": counts,
            "sensors": sensors,
            "events": latest,
            "incidents": self.cases(),
            "services": types,
            "origins": origins,
            "buckets": buckets,
        }
