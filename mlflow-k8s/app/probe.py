"""Check a Kubernetes Service from a separate client pod."""

import argparse
import json
import math
import re
import sys
import time
from http.client import HTTPConnection, HTTPException
from ipaddress import IPv4Address

from app.model import fit, predict

SERVICE = "batch-api"
JOB = {"input_mb": 2048, "workers": 4, "queue_depth": 3}


def request(host, path, expected, payload=None):
    # A fresh direct TCP connection per request avoids proxies and keep-alive affinity.
    conn = HTTPConnection(host, 8000, timeout=2)
    try:
        if payload is None:
            conn.request("GET", path)
        else:
            conn.request("POST", path, json.dumps(payload), {"Content-Type": "application/json"})
        response = conn.getresponse()
        if response.status != expected:
            raise RuntimeError(f"{host}{path} returned {response.status}, expected {expected}")
        if payload is not None and expected == 200:
            return json.loads(response.read(65536))
    finally:
        conn.close()


def check(args, kind, seconds):
    request(SERVICE, "/livez", 200)
    request(SERVICE, "/readyz", 200)
    request(SERVICE, "/predict", 422, {**JOB, "workers": 0})
    for i in range(12):
        data = request(SERVICE, "/predict", 200, JOB)
        if not isinstance(data, dict):
            raise RuntimeError("Expected a JSON object")
        if (type(data.get("version")) is not int or data["version"] != args.version
                or data.get("kind") != kind or data.get("run_id") != args.run_id):
            raise RuntimeError(f"Prediction {i + 1} has unexpected model identity")
        actual = data.get("seconds")
        if type(actual) is not float or not math.isclose(actual, seconds, rel_tol=0, abs_tol=0.001):
            raise RuntimeError(f"Prediction {i + 1} differs from {seconds:.6f} seconds")
    if args.unready_ip:
        host = str(args.unready_ip)
        request(host, "/livez", 200)
        request(host, "/readyz", 503)
        request(host, "/predict", 503, JOB)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", type=int, required=True, choices=(1, 2))
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--unready-ip", type=IPv4Address)
    args = parser.parse_args(argv)
    if not re.fullmatch(r"[a-fA-F0-9]{32}", args.run_id):
        parser.error("--run-id must contain exactly 32 hexadecimal characters")
    kind = "baseline" if args.version == 1 else "candidate"
    seconds = predict(fit(kind), **JOB)
    # Restart the entire batch after a transition. Never count partial successes.
    for attempt in range(1, 6):
        try:
            check(args, kind, seconds)
        except (OSError, HTTPException, ValueError, RuntimeError) as error:
            print(f"Probe attempt {attempt}/5 failed: {error}", file=sys.stderr)
            if attempt == 5:
                return 1
            time.sleep(0.5)
        else:
            extra = " unready=200/503/503" if args.unready_ip else ""
            print(f"PASS v{args.version} {kind} run_id={args.run_id} service=12/12 "
                  f"seconds={seconds:.3f} live/ready=200/200 invalid=422{extra}")
            return 0


if __name__ == "__main__":
    sys.exit(main())
