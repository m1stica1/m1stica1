"""Local-only HTTP interface for a fresh model registry per container."""

import json
import signal
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlsplit

from .registry import Conflict, Registry


class Handler(BaseHTTPRequestHandler):
    def respond(self, code, payload):
        data = json.dumps(payload, allow_nan=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def dispatch(self):
        db = self.server.registry
        path = urlsplit(self.path).path.strip("/").split("/")
        # HTTPServer processes one request at a time, including the version check.
        match (self.command, path):
            case "GET", ["health"]:
                return {"ready": True}
            case "GET", ["queue"]:
                return [{"kind": "seasonal"}, {"kind": "underfit"}]
            case "POST", ["stage", kind]:
                return db.stage(kind)
            case "POST", ["decide", run_id, action]:
                return db.decide(int(run_id), action)
            case "POST", ["rollback"]:
                return db.rollback()
            case "GET", ["forecast"]:
                return {"active": db.active, "minute": 12960, "requests_per_second": db.forecast(12960)}
            case "GET", ["verify"]:
                return db.verify()
            case _:
                raise LookupError("route not found")

    def do_GET(self):
        try:
            self.respond(200, self.dispatch())
        except Conflict as exc:
            self.respond(409, {"error": str(exc)})
        except ValueError as exc:
            self.respond(400, {"error": str(exc)})
        except LookupError as exc:
            self.respond(404, {"error": str(exc)})

    do_POST = do_GET

    def log_request(self, code="-", size="-"):
        if self.path != "/health":
            super().log_request(code, size)


if __name__ == "__main__":
    def stop(signum, frame):
        raise SystemExit(0)

    signal.signal(signal.SIGTERM, stop)
    with HTTPServer(("0.0.0.0", 8080), Handler) as server:
        server.registry = Registry()
        server.serve_forever()
