"""Smoke test for the provisioned dashboard and its live Prometheus data source."""

import argparse
import json
import math
import sys
import time
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen


DASHBOARD = Path(__file__).resolve().parents[1] / "grafana/dashboards/checkout.json"
SOURCE = "checkout-prom"


def get(url):
    with urlopen(url, timeout=5) as response:
        return json.load(response)


def check(port):
    api = f"http://127.0.0.1:{port}/api"
    prom = f"{api}/datasources/proxy/uid/{SOURCE}/api/v1"
    spec = json.loads(DASHBOARD.read_text(encoding="utf-8"))
    live = get(f"{api}/dashboards/uid/{spec['uid']}")["dashboard"]
    panels = {p["id"]: p for p in live["panels"]}
    if len(panels) != len(spec["panels"]):
        raise ValueError("dashboard panel count changed")

    rules = {r["name"]: r["health"] for group in get(prom + "/rules")["data"]["groups"]
             for r in group["rules"]}
    required = {"CheckoutHighErrorRate", "CheckoutUnavailable", "checkout:requests:rate30s",
                "checkout:errors:ratio30s", "checkout:duration_seconds:p95_30s"}
    if not all(rules.get(name) == "ok" for name in required):
        raise ValueError(f"rules not ready: {rules}")

    results = {}
    for expected in spec["panels"]:
        panel = panels[expected["id"]]
        expressions = [target["expr"] for target in panel["targets"]]
        if (panel["datasource"]["uid"] != SOURCE or
                expressions != [target["expr"] for target in expected["targets"]]):
            raise ValueError(f"{panel['title']}: data source or query has drifted")
        for expr, target in zip(expressions, expected["targets"]):
            data = get(prom + "/query?" + urlencode({"query": expr}))["data"]["result"]
            if len(data) != 1 or not math.isfinite(float(data[0]["value"][1])):
                raise ValueError(f"{panel['title']}: expected one finite value")
            results[target["legendFormat"]] = float(data[0]["value"][1])
    if results["Scrape health"] != 1 or results["Throughput"] <= 0:
        raise ValueError("checkout is not serving traffic")
    return f"{len(panels)} panels, {len(required)} rules, {len(results)} queries", results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--grafana-port", type=int, default=3000)
    parser.add_argument("--timeout", type=int, default=120, help="startup grace period in seconds")
    args = parser.parse_args()
    deadline = time.monotonic() + args.timeout
    while True:
        try:
            summary, data = check(args.grafana_port)
            print("PASS", summary)
            print(json.dumps(data, indent=2))
            return 0
        except (OSError, ValueError, KeyError) as error:
            if time.monotonic() >= deadline:
                print(f"FAIL: {error}", file=sys.stderr)
                return 1
            time.sleep(3)


if __name__ == "__main__":
    sys.exit(main())
