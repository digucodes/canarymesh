import json, os, socket, subprocess, sys, time, urllib.request
from pathlib import Path
from tempfile import TemporaryDirectory


class Workstation:
    def __enter__(self):
        self.temp = TemporaryDirectory()
        self.folder = Path(self.temp.name)
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            self.port = sock.getsockname()[1]
        self.token = "test-only-local-token"
        self.env = dict(
            os.environ,
            CANARYMESH_DATA=str(self.folder / "mesh"),
            CLOUDSENTRY_DATA=str(self.folder / "cloud"),
            CANARYMESH_INGEST_TOKEN=self.token,
        )
        self.proc = subprocess.Popen(
            [sys.executable, "app.py", "--port", str(self.port)],
            cwd=Path(__file__).resolve().parents[1],
            env=self.env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        for _ in range(100):
            try:
                with urllib.request.urlopen(self.url("/"), timeout=0.2) as r:
                    if r.status == 200:
                        return self
            except OSError:
                time.sleep(0.05)
        self.__exit__(None, None, None)
        raise RuntimeError("Workstation failed to start")

    def url(self, path):
        return "http://127.0.0.1:" + str(self.port) + path

    def request(self, path, body=None, headers=None):
        hdr = {"Content-Type": "application/json", **(headers or {})}
        req = urllib.request.Request(
            self.url(path),
            data=json.dumps(body).encode() if body is not None else None,
            headers=hdr,
        )
        with urllib.request.urlopen(req, timeout=5) as r:
            return json.load(r)

    def __exit__(self, *_):
        self.proc.terminate()
        try:
            self.proc.wait(3)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait()
        self.temp.cleanup()
