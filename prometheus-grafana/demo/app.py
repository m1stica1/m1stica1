"""Synthetic checkout metrics computed from completed seconds since startup."""

import os
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit


CYCLE = 300
INCIDENT_START, INCIDENT_END = 120, 210
BUCKETS_MS = (50, 100, 250, 500, 1000, 2000, 5000)
# Latency in milliseconds -> observations per second across both HTTP statuses.
NORMAL = {100: 95, 250: 5}
INCIDENT = {500: 85, 1000: 10, 2000: 5}


def metrics(elapsed: int) -> str:
    """Derive cumulative counters in constant time regardless of scrape frequency."""
    cycles, phase = divmod(elapsed, CYCLE)
    degraded = cycles * (INCIDENT_END - INCIDENT_START)
    degraded += max(0, min(phase, INCIDENT_END) - INCIDENT_START)
    healthy = elapsed - degraded
    errors = healthy + 10 * degraded

    counts = {ms: rate * healthy for ms, rate in NORMAL.items()}
    counts.update({ms: rate * degraded for ms, rate in INCIDENT.items()})
    total = sum(counts.values())
    duration_ms = sum(ms * count for ms, count in counts.items())
    name = "checkout_request_duration_seconds"
    lines = [
        "# HELP checkout_requests_total Simulated checkout requests by HTTP status.",
        "# TYPE checkout_requests_total counter",
        f'checkout_requests_total{{status="200"}} {total - errors}',
        f'checkout_requests_total{{status="500"}} {errors}',
        f"# HELP {name} Simulated checkout latency in seconds across all statuses.",
        f"# TYPE {name} histogram",
    ]
    for bound in BUCKETS_MS:
        cumulative = sum(count for ms, count in counts.items() if ms <= bound)
        lines.append(f'{name}_bucket{{le="{bound / 1000:g}"}} {cumulative}')
    lines.extend([
        f'{name}_bucket{{le="+Inf"}} {total}',
        f"{name}_sum {duration_ms / 1000:.3f}",
        f"{name}_count {total}",
    ])
    return "\n".join(lines) + "\n"


def make_server(host="127.0.0.1", port=8000, clock=time.monotonic):
    started = clock()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            path = urlsplit(self.path).path
            if path == "/metrics":
                body = metrics(int(clock() - started)).encode("ascii")
                content_type = "text/plain; version=0.0.4; charset=utf-8"
            elif path == "/healthz":
                body = b"ok\n"
                content_type = "text/plain; charset=utf-8"
            else:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_request(self, code="-", size="-"):
            # Regular probes would otherwise dominate the container log.
            if code != 200:
                super().log_request(code, size)

    return ThreadingHTTPServer((host, port), Handler)


if __name__ == "__main__":
    host = os.getenv("HOST", "127.0.0.1")
    port = int(os.getenv("PORT", "8000"))
    with make_server(host, port) as server:
        print(f"Serving checkout metrics at http://{host}:{server.server_port}/metrics", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
