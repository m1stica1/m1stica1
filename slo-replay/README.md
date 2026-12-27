# SLO Incident Replay

When should a burst of errors page an operator? This offline Python lab replays a 15-minute incident against a **99.9% availability objective**. The first bad minute breaches the short window. The alert fires eight minutes later, then clears while the hourly error rate is still high.

![From minute 69 until minute 80 both windows meet the 14.4× burn threshold. The 5-minute rate then drops to 1×.](timeline.svg)

## Run the demo

Use Python 3.12. Start at the root of [the cloned repository](https://github.com/m1stica1/m1stica1). The replay runs offline with the standard library.

```sh
cd slo-replay
python replay.py
python replay.py --series > timeline.csv
python -m unittest discover -s tests -v
```

The demo generates 1,000 requests per minute for 150 minutes. Each minute normally has one error. Minutes 61–75 each have 100 errors. The chart shows minutes 55–90 of the exported time series.

```text
SLO 99.9% | fire when both 5m and 60m burn >= 14.4x
minute   1  UNKNOWN   5m      -  60m      -
minute  60  OK        5m   1.00  60m   1.00
minute  69  FIRING    5m 100.00  60m  15.85
minute  80  RESOLVED  5m   1.00  60m  25.75
Observed: 150 samples | 150000 requests | 1635 errors
```

## How the alert works

For each trailing window, including the current minute, [the evaluator](replay.py) computes

```text
burn rate = (sum(errors) / sum(requests)) / (1 - 0.999)
```

A 1× burn spends the error budget at the target rate. With constant traffic, 14.4× for one hour consumes 2% of a 30-day budget (14.4 / 720). This example models one fast-burn alert. It does not evaluate monthly SLO compliance.

Both the **5-minute** and **60-minute** rates must reach **14.4×** to fire. The calculation weights requests equally and compares exact fractions before rounding for display.

| Minute | 5m | 60m | What the operator sees |
| ---: | ---: | ---: | --- |
| 61 | 20.80× | 2.65× | A burst begins. Only the short window crosses the threshold. |
| 68 | 100.00× | 14.20× | The hourly rate is still below the threshold. |
| 69 | 100.00× | 15.85× | Both windows breach. The alert fires. |
| 80 | 1.00× | 25.75× | Five normal minutes clear the alert. The hourly window still contains the incident. |

## Replay your own CSV

Run `python replay.py input.csv` for state changes or `python replay.py input.csv --series` for every sample. Use a UTF-8 file with the exact header below and one row per completed minute. The values are per-minute counts. Convert cumulative counters to deltas first.

```csv
minute,requests,errors
1,1000,1
2,0,0
3,900,8
```

- Minute numbers must be positive, unique and strictly increasing. Counts must be unsigned integers with `errors <= requests`.
- A missing minute resets both windows. The next observed sample starts a new warm-up. No missing samples are fabricated.
- A recorded idle minute (`0,0`) preserves continuity. A window with no requests or incomplete history has no rate. If either rate is unavailable, the alert state is `UNKNOWN`. The three-row example stays in this state.
- The export adds `burn_5m,burn_60m,state`. Missing rates are blank. The summary prints `RESOLVED` only for a direct `FIRING` → `OK` transition. A telemetry gap cannot be counted as recovery.
- Invalid input exits with code 2. Discard partial output from failed runs because processing is streaming.

## Operator runbook

1. **UNKNOWN** — Check collection timestamps and request volume. Distinguish missing telemetry from an idle service before interpreting the alert.
2. **FIRING** — Confirm user impact, break errors down by endpoint and compare their onset with recent releases. If a change is implicated, follow the service's rollback procedure.
3. **RESOLVED** — Verify the short-window recovery, keep watching the hourly rate and record the incident timeline for review.

[11 tests](tests/test_replay.py) passed locally on Python 3.12.16. They cover alert timing, boundary conditions, uneven traffic, missing data, CSV validation and export. This AI-assisted learning lab uses synthetic traffic and sends no notifications.
