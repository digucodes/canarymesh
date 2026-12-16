"""Small, dependency-free HTTP boundary for a loopback security workstation."""

import argparse
import json
import mimetypes
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent
MAX_BODY = 12 * 1024 * 1024


class APIError(Exception):
    def __init__(self, status, message):
        self.status, self.message = status, message


def serve(handler, port):
    class Request(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def reply(self, status, raw, type_):
            self.send_response(status)
            self.send_header("Content-Type", type_)
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
            )
            self.end_headers()
            self.wfile.write(raw)

        def json(self, value, status=200):
            self.reply(
                status,
                json.dumps(value, ensure_ascii=False, default=str).encode(),
                "application/json; charset=utf-8",
            )

        def handle_request(self):
            try:
                host = self.headers.get("Host", "").split(":")[0]
                if host not in ("127.0.0.1", "localhost"):
                    raise APIError(403, "Loopback Host header required")
                url = urlsplit(self.path)
                if not url.path.startswith("/api/"):
                    if self.command != "GET":
                        raise APIError(405, "Method not allowed")
                    filename = {
                        "/": "index.html",
                        "/app.js": "app.js",
                        "/style.css": "style.css",
                    }.get(url.path)
                    if filename is None:
                        raise APIError(404, "Not found")
                    path = ROOT / "static" / filename
                    self.reply(
                        200,
                        path.read_bytes(),
                        mimetypes.guess_type(filename)[0] + "; charset=utf-8",
                    )
                    return
                body = None
                if self.command == "POST":
                    origin = self.headers.get("Origin")
                    if origin and origin not in (
                        "http://" + self.headers.get("Host", ""),
                        "https://" + self.headers.get("Host", ""),
                    ):
                        raise APIError(403, "Cross-origin request rejected")
                    if (
                        self.headers.get("Content-Type", "").split(";")[0]
                        != "application/json"
                    ):
                        raise APIError(415, "Expected JSON")
                    length = int(self.headers.get("Content-Length", 0))
                    if not 0 < length <= MAX_BODY:
                        raise APIError(413, "Invalid body size")
                    try:
                        body = json.loads(self.rfile.read(length))
                    except (ValueError, UnicodeError) as exc:
                        raise APIError(400, "Invalid JSON") from exc
                self.json(handler(self.command, url.path, body, self.headers))
            except APIError as exc:
                self.close_connection = True
                self.json({"error": exc.message}, exc.status)
            except (ValueError, KeyError, TypeError) as exc:
                self.json({"error": str(exc)}, 400)
            except Exception:
                self.log_error("Internal service error")
                self.json(
                    {"error": "Internal service error; check application logs."}, 500
                )

        do_GET = do_POST = handle_request

        def log_message(self, fmt, *args):
            if os.environ.get("APP_HTTP_LOG") == "1":
                super().log_message(fmt, *args)

    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=port)
    args = parser.parse_args()
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Request)
    print(f"Workstation ready: http://127.0.0.1:{args.port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.server_close()
