"""Loopback-only, high-port decoys for a repeatable benign lab demo.
No credentials, request bodies, external hosts or exploitable services."""

import argparse, datetime, json, os, threading, time, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


def lab(log):
    mutex = threading.Lock()
    servers = []

    def make(node):
        class Decoy(BaseHTTPRequestHandler):
            def do_GET(self):
                event = {
                    "node_id": node,
                    "src_host": self.client_address[0],
                    "src_port": self.client_address[1],
                    "dst_host": "127.0.0.1",
                    "dst_port": self.server.server_port,
                    "logtype": 3000,
                    "utc_time": datetime.datetime.now(
                        datetime.timezone.utc
                    ).isoformat(),
                }
                with mutex, log.open("a") as out:
                    out.write(json.dumps(event) + "\n")
                self.send_response(404)
                self.end_headers()
                self.wfile.write(b"Not found")

            def log_message(self, *_):
                pass

        return Decoy

    for n in ("lab-dmz", "lab-office"):
        s = ThreadingHTTPServer(("127.0.0.1", 0), make(n))
        servers.append(s)
        threading.Thread(target=s.serve_forever, daemon=True).start()
    try:
        for _ in range(5):
            for s in servers:
                try:
                    urllib.request.urlopen(
                        f"http://127.0.0.1:{s.server_port}/", timeout=2
                    )
                except urllib.error.HTTPError as e:
                    if e.code != 404:
                        raise
    finally:
        for s in servers:
            s.shutdown()
            s.server_close()
    print(f"Generated 10 benign loopback events in {log}")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--log", type=Path, default=Path(".data/live.jsonl"))
    args = p.parse_args()
    args.log.parent.mkdir(parents=True, exist_ok=True)
    lab(args.log)
