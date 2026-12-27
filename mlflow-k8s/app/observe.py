"""Check the provisioned dashboard and query its real data source from the probe Pod."""

import json
import math
import sys
import time
from urllib.parse import urlencode
from urllib.request import urlopen


GRAFANA = "http://grafana:3000/api"
PROM = GRAFANA + "/datasources/proxy/uid/prometheus/api/v1"
JOB = 'job="batch-api"'


def get(url):
    with urlopen(url, timeout=5) as response:
        return json.load(response)


def query(expr):
    data = get(PROM + "/query?" + urlencode({"query": expr}))["data"]["result"]
    values = [float(row["value"][1]) for row in data]
    if not values or not all(map(math.isfinite, values)):
        raise ValueError(f"No finite result for {expr}")
    return data


def check_panels(spec):
    live = get(GRAFANA + "/dashboards/uid/" + spec["uid"])["dashboard"]
    panels = {p["id"]: p for p in live["panels"]}
    if not spec["panels"] or len(panels) != len(spec["panels"]):
        raise ValueError("Unexpected panel count")
    for expected in spec["panels"]:
        panel = panels[expected["id"]]
        exprs = [target["expr"] for target in panel["targets"]]
        if (panel["datasource"]["uid"] != "prometheus" or not exprs or
                exprs != [target["expr"] for target in expected["targets"]]):
            raise ValueError(f"Incorrect data source or PromQL for {expected['title']}")
        for expr in exprs:
            query(expr)
    return len(panels)


def check_stage(stage):
    version = "1" if stage == "baseline" else "2"
    stalled = stage == "stalled"
    models = query("batch_model_ready{" + JOB + "}")
    pins = sorted((m["metric"]["version"], float(m["value"][1])) for m in models)
    expected = [(version, 1.0)] * 2 + ([("9999", 0.0)] if stalled else [])
    if pins != expected:
        raise ValueError(f"Unexpected model readiness {pins}")
    up = query("up{" + JOB + "}")
    targets = {m["metric"]["pod"] for m in up if float(m["value"][1]) == 1}
    if len(up) != len(pins) or targets != {m["metric"]["pod"] for m in models}:
        raise ValueError("Scrape targets do not match model Pods")

    rules = {r["name"]: r for group in get(PROM + "/rules")["data"]["groups"]
             for r in group["rules"]}
    load = rules["BatchModelLoadFailed"]
    shortage = rules["BatchReplicaShortage"]
    if (load["health"] != "ok" or shortage["health"] != "ok" or
            shortage["state"] != "inactive" or
            load["state"] != ("firing" if stalled else "inactive")):
        raise ValueError(f"Alerts load={load['state']} shortage={shortage['state']}")
    if stalled:
        failed = next(m["metric"]["pod"] for m in models if m["metric"]["version"] == "9999")
        labels = [a["labels"] for a in load["alerts"] if a["state"] == "firing"]
        if [(s["version"], s["pod"]) for s in labels] != [("9999", failed)]:
            raise ValueError("Load alert does not identify the rejected Pod")
        query('batch_predict_requests_total{' + JOB + ',version="9999",status="503"} >= 1')
    active = JOB + f',version="{version}"'
    query('sum(batch_predict_requests_total{' + active + ',status="422"}) >= 1')
    query('sum(batch_predict_requests_total{' + active + ',status=~"5.."}) == 0')
    query('sum(rate(batch_prediction_seconds_count{' + active + '}[20s])) > 0')
    return (f"targets={len(up)} ready=2 version={version} "
            f"load_alert={load['state']} shortage={shortage['state']}")


def main():
    stage = sys.argv[1]
    spec = json.load(sys.stdin)
    deadline = time.monotonic() + 75
    while True:
        try:
            summary = check_stage(stage)
            count = check_panels(spec)
            print(f"MONITOR {stage} {summary} panels={count}")
            return
        except (ValueError, KeyError, OSError) as exc:
            if time.monotonic() >= deadline:
                raise RuntimeError(f"Monitoring failed at {stage}: {exc}") from exc
            time.sleep(2)


if __name__ == "__main__":
    main()
