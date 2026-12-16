import os, hmac
from pathlib import Path
from engine import Store
from web import serve, APIError
from demo import demo

DATA = Path(os.environ.get("CANARYMESH_DATA", Path(__file__).parent / ".data"))
store = Store(DATA / "events.sqlite3")


def route(method, path, body, headers):
    if (method, path) == ("GET", "/api/dashboard"):
        return store.dashboard()
    if (method, path) == ("POST", "/api/demo"):
        return store.ingest(demo(), "demo")
    if (method, path) == ("POST", "/api/import"):
        return store.ingest(body["events"], "import")
    if (method, path) == ("POST", "/api/ingest"):
        token = os.environ.get("CANARYMESH_INGEST_TOKEN")
        if not token or not hmac.compare_digest(
            headers.get("Authorization", ""), "Bearer " + token
        ):
            raise APIError(
                401, "Set CANARYMESH_INGEST_TOKEN and authenticate the collector"
            )
        return store.ingest(body["events"], "live")
    if (method, path) == ("POST", "/api/status"):
        store.status(body["id"], body["status"])
        return {"ok": True}
    raise APIError(404, "Unknown endpoint")


if __name__ == "__main__":
    serve(route, 8082)
