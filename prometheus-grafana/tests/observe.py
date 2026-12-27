"""Verify completed checkout alert episodes from local Prometheus history."""

import argparse
import json
import math
import time
from http.client import HTTPConnection, HTTPException
from urllib.parse import urlencode


STEP = 5
LAB = 'environment="lab",service="checkout"'
ERROR = "CheckoutHighErrorRate"
OUTAGE = "CheckoutUnavailable"


def query(expr, times):
    params = urlencode(dict(query=expr, start=times[0], end=times[-1], step=STEP))
    client = HTTPConnection("127.0.0.1", 9090, timeout=5)
    try:
        client.request("GET", "/api/v1/query_range?" + params)
        response = client.getresponse()
        if response.status != 200:
            raise ValueError("range query failed")
        payload = json.load(response)
        if payload["status"] != "success" or payload["data"]["resultType"] != "matrix":
            raise ValueError("unexpected response")
        return payload["data"]["result"]
    finally:
        client.close()


def series(expr, times):
    rows = query(expr, times)
    if not rows:
        return {}
    if len(rows) != 1:
        raise ValueError("expected one lab series")
    return {t: float(v) for t, v in rows[0]["values"] if math.isfinite(float(v))}


def episode(name, times, states, up, errors, traffic):
    # Keep pending and firing in the same contiguous episode. Require a
    # matching firing sample because scrapes and rule evaluations can be offset.
    pending = firing = matched = 0
    for t in times:
        state = states.get(t)
        if state and (t - STEP not in states or (state == "pending" and firing)):
            pending = firing = matched = 0
        online = up.get(t) == 1
        rate = errors.get(t)
        enough = traffic.get(t, 0) >= 10
        if state == "pending":
            pending += 1
        elif state == "firing":
            firing += 1
            if name == OUTAGE:
                matched += int(not online)
            elif online and enough and rate is not None and rate > 0.05:
                matched += 1
        else:
            recovered = online and (name == OUTAGE or
                                    (enough and rate is not None and rate <= 0.05))
            if pending and matched and recovered:
                return pending, firing, matched
    return None


def observe(minutes):
    end = int(time.time())
    times = range(end - minutes * 60, end + 1, STEP)
    up = series(f'max(up{{job="checkout",{LAB}}})', times)
    errors = series(f"checkout:errors:ratio30s{{{LAB}}}", times)
    traffic = series(f"checkout:requests:rate30s{{{LAB}}}", times)
    alerts = {ERROR: {}, OUTAGE: {}}
    for row in query(f'ALERTS{{{LAB},alertname=~"{ERROR}|{OUTAGE}"}}', times):
        labels = row["metric"]
        states = alerts[labels["alertname"]]
        for t, value in row["values"]:
            if float(value) == 1:
                states[t] = labels["alertstate"]

    print(f"Window {minutes}m, step {STEP}s, up=1 samples {sum(v == 1 for v in up.values())}")
    passed = True
    for name, states in alerts.items():
        result = episode(name, times, states, up, errors, traffic)
        if result:
            pending, firing, matched = result
            print(f"PASS {name} pending={pending} firing={firing} matched={matched} recovered")
        else:
            passed = False
            values = list(states.values())
            print(f"INCOMPLETE {name} pending={values.count('pending')} firing={values.count('firing')}")
    return 0 if passed else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--minutes", type=int, default=15, help="lookback in whole minutes")
    args = parser.parse_args()
    if not 1 <= args.minutes <= 900:
        parser.error("--minutes must be between 1 and 900")
    try:
        return observe(args.minutes)
    except (OSError, HTTPException, ValueError, KeyError, TypeError):
        print("INCOMPLETE: no usable Prometheus response. Check the local stack.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
