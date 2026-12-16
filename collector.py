"""Tail a local OpenCanary JSONL file; checkpoint only after API acceptance.
Replay is safe because ingestion is idempotent. Run against your own lab."""

import argparse, json, os, time, urllib.request
from pathlib import Path


def tail_once(path, checkpoint, url, token):
    try:
        state = json.loads(checkpoint.read_text())
    except (FileNotFoundError, ValueError):
        state = {}
    with path.open("rb") as f:
        stat = os.fstat(f.fileno())
        offset = (
            state.get("offset", 0)
            if state.get("inode") == stat.st_ino
            and state.get("device") == stat.st_dev
            and state.get("offset", 0) <= stat.st_size
            else 0
        )
        f.seek(offset)
        rows = []
        while len(rows) < 500:
            before = f.tell()
            line = f.readline(65537)
            if not line:
                break
            if not line.endswith(b"\n"):
                if len(line) > 65536:
                    raise ValueError("Oversized log record; rotate or sanitize the log")
                f.seek(before)
                break
            try:
                raw = json.loads(line)
                fields = (
                    "node_id",
                    "src_host",
                    "dst_host",
                    "src_port",
                    "dst_port",
                    "logtype",
                    "utc_time",
                    "local_time",
                    "timestamp",
                )
                rows.append(
                    {k: raw[k] for k in fields if k in raw}
                    if isinstance(raw, dict)
                    else None
                )
            except (ValueError, UnicodeError):
                rows.append(None)
        position = f.tell()
    if rows:
        req = urllib.request.Request(
            url,
            data=json.dumps({"events": rows}).encode(),
            headers={
                "Content-Type": "application/json",
                "Authorization": "Bearer " + token,
            },
        )
        with urllib.request.urlopen(req, timeout=15) as response:
            receipt = json.load(response)
        tmp = checkpoint.with_suffix(".tmp")
        tmp.write_text(
            json.dumps(
                {"inode": stat.st_ino, "device": stat.st_dev, "offset": position}
            )
        )
        os.replace(tmp, checkpoint)
        print(json.dumps(receipt), flush=True)
    return len(rows)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("log", type=Path)
    p.add_argument("--checkpoint", type=Path, default=Path(".data/collector.json"))
    p.add_argument("--url", default="http://127.0.0.1:8082/api/ingest")
    p.add_argument("--follow", action="store_true")
    args = p.parse_args()
    token = os.environ.get("CANARYMESH_INGEST_TOKEN")
    if not token:
        p.error("CANARYMESH_INGEST_TOKEN is required")
    args.checkpoint.parent.mkdir(parents=True, exist_ok=True)
    while True:
        tail_once(args.log, args.checkpoint, args.url, token)
        if not args.follow:
            break
        time.sleep(2)
