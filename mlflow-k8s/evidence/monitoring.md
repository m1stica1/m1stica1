# Monitoring a failed model release

**Local acceptance run · 27 December 2026** · [Reproduce](../README.md#run-the-drill) · [Dashboard JSON](../monitoring/batch.json) · [Prometheus samples](prometheus.csv)

The new Pod answered scrapes with HTTP 200 but could not serve predictions. Prometheus raised the model warning for version 9999 while both v2 workers remained ready. After the runner rolled back the Deployment, the warning cleared.

![Readiness timeline, load warning, API throughput and prediction values across two minutes](monitoring.svg)

## What the checks observed

| Stage | Scrapes up | Models ready | Load warning | Replica shortage | Panel queries | Verified predictions |
| --- | ---: | ---: | --- | --- | ---: | ---: |
| Baseline v1 | 2 | 2 | Inactive | Inactive | 10/10 | 12/12 |
| Candidate v2 | 2 | 2 | Inactive | Inactive | 10/10 | 12/12 |
| Missing v9999 | 3 | 2 | **Firing** | Inactive | 10/10 | 12/12 |
| Restored v2 | 2 | 2 | Inactive | Inactive | 10/10 | 12/12 |

The run used kind 0.33.0, Kubernetes 1.37.0, MLflow 3.19.0, FastAPI 0.169.0, Prometheus 3.17.0 and Grafana 13.4.1. The [runner](../drill.py) executed 26 Python tests, validated both rules and passed all 11 alert expectations across [three scenarios](../monitoring/rules.test.yml) with `promtool`.

At each stage the [monitoring check](../app/observe.py) obtained the provisioned dashboard from Grafana's API, matched its data source and PromQL to the file, and ran all ten expressions through the Grafana data source proxy. Each query returned finite values. This test covers provisioning and data flow. The chart above is drawn from Prometheus samples, independently of Grafana's browser rendering.

## Reading the timeline

- **Cold start** — Prometheus started before the API. The shortage alert briefly fired and the background load generator logged seven refused connections before the first workers became available. All four verification batches ran after readiness. The chart starts at the first two-ready sample.
- **14:03:10 UTC** — the time series for v9999 first reported zero readiness. Both v2 Pods still reported one. The load alert was firing at 14:03:16 UTC.
- **14:03:52 UTC** — the direct diagnostic POST to v9999 was visible as one 503. The two v2 Pods recorded zero 5xx responses. The probe validated the expected version, run ID and estimate through the Service.
- **14:03:54 UTC** — the failed series and load warning were gone following rollback. Scrape success returned to 100% as discovery removed the terminating target. A rate graph can still show the 503 until its 20-second window expires.

[The CSV](prometheus.csv) contains 61 samples on a two-second grid from 14:02:38 to 14:04:38 UTC, rounded to five decimal places. Blank fields mean no sample for that version or window. Zero is a reported value. `scraped_pods` counts successful targets. `ready_v*` sums the readiness gauges per version. The two alert columns count firing alerts. The version-specific 5xx columns sum Pod counters, which can disappear when a Pod is removed.

On the synthetic workload, the v2 HTTP p95 estimates ranged from **2.42 to 4.00 ms** while the mean predicted job duration ranged from **39.00 to 170.43 s**. These measurements describe this run and its varying inputs. The 48 assertions are a sample of Service behavior, separate from ongoing background requests.

## Selected runner output

```text
Ran 26 tests in 0.676s
OK
PASS v1 baseline run_id=c407b25793bf4795a73c0cec7a32316a service=12/12 seconds=99.006 live/ready=200/200 invalid=422
MONITOR baseline targets=2 ready=2 version=1 load_alert=inactive shortage=inactive panels=10
PASS v2 candidate run_id=801e1d5779754c3cb0116761197efb59 service=12/12 seconds=90.414 live/ready=200/200 invalid=422
MONITOR candidate targets=2 ready=2 version=2 load_alert=inactive shortage=inactive panels=10
Verified stalled update and exactly two ready v2 endpoints
PASS v2 candidate run_id=801e1d5779754c3cb0116761197efb59 service=12/12 seconds=90.414 live/ready=200/200 invalid=422 unready=200/503/503
MONITOR stalled targets=3 ready=2 version=2 load_alert=firing shortage=inactive panels=10
PASS v2 candidate run_id=801e1d5779754c3cb0116761197efb59 service=12/12 seconds=90.414 live/ready=200/200 invalid=422
MONITOR restored targets=2 ready=2 version=2 load_alert=inactive shortage=inactive panels=10
PASS: versions 1 -> 2 -> refused 9999 -> restored 2
```
