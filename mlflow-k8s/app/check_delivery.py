"""Verify Alertmanager delivery from a client inside the lab namespace."""

import json
import sys
import time
from urllib.request import urlopen

from prometheus_client.parser import text_string_to_metric_families
from app.observe import get, query

AM = "http://alertmanager:9093"
MODEL = "BatchModelLoadFailed"
API = "BatchAPIDown"
EXPECTED = [
    ("FIRING", MODEL, "warning"),
    ("RESOLVED", MODEL, "warning"),
    ("FIRING", API, "critical"),
    ("RESOLVED", API, "critical"),
]


def check_messages(events, step):
    if len(events) != step:
        raise ValueError(f"Expected {step} Telegram messages, got {len(events)}")
    for event, (state, name, severity) in zip(events, EXPECTED):
        text = event["text"]
        prefix = f"[{state}] {name} · {severity}\nBatch lab · batch-api"
        if name == MODEL:
            prefix += " · v9999"
        if not text.startswith(prefix + "\n") or len(text.strip().splitlines()) != 3:
            raise ValueError("Unexpected Telegram status, subject or detail")


def counters():
    with urlopen(AM + "/metrics", timeout=4) as response:
        families = text_string_to_metric_families(response.read().decode())
    totals = {"alertmanager_notifications_total": 0, "alertmanager_notifications_failed_total": 0}
    for family in families:
        for sample in family.samples:
            if sample.name in totals and sample.labels.get("integration") == "telegram":
                totals[sample.name] += int(sample.value)
    return totals["alertmanager_notifications_total"], totals["alertmanager_notifications_failed_total"]


def check(step, live):
    expected = {1: MODEL, 3: API}.get(step)
    alerts = get(AM + "/api/v2/alerts")
    active = sorted(a["labels"]["alertname"] for a in alerts if a["status"]["state"] == "active")
    if active != ([expected] if expected else []):
        raise ValueError(f"Unexpected active alerts {active}")
    success = int(step != 3)
    query(f'probe_success{{job="batch-probe"}} == {success}')
    query('up{job="batch-probe"} == 1')
    query('sum(batch_model_ready{job="batch-api"}) == 2')
    total, failed = counters()
    if failed or total != step:
        raise ValueError(f"Notifications attempted={total} failed={failed} expected={step}")
    if not live:
        check_messages(get("http://telegram-stub:8080/events"), step)
    return (f"NOTIFY step={step} receiver={'telegram' if live else 'local'} "
            f"active={expected or 'none'} probe={success} ready=2 sent={total} failed={failed}")


def main():
    step, mode = int(sys.argv[1]), sys.argv[2]
    deadline = time.monotonic() + 55
    while True:
        try:
            print(check(step, mode == "live"))
            return
        except (ValueError, KeyError, OSError) as exc:
            if time.monotonic() >= deadline:
                raise RuntimeError(f"Notification check failed at step {step}: {exc}") from exc
            time.sleep(2)


if __name__ == "__main__":
    main()
