# Initial rollout test · 27 December 2026

This run predates the monitoring integration. See the [monitored rollout](monitoring.md) for the expanded test suite and Prometheus alert checks.

**Passed** · 22 tests in an isolated container · 48 out of 48 sampled predictions matched · explicit rollback to v2 verified.

[Reproduce the drill](../README.md#run-the-drill) · [Test code](../tests/) · [Deployment checks](../drill.py) · [HTTP checks](../app/probe.py)

![Results by rollout stage](rollout.svg)

## Environment

Ran `python drill.py` on Windows with Python 3.12.16 and Docker Engine 29.9.2 running Linux amd64 containers. kind 0.33.0 created a single Kubernetes 1.37.0 node. The client was kubectl 1.38.0. MLflow 3.19.0, the training Job, the FastAPI 0.169.0 replicas and the probe Pod ran inside the cluster.

## Training Job output

The two MLflow runs used the same 480 training jobs and 120 later evaluation jobs. Below is the formatted JSON payload of the Job's `RELEASES` line. The IDs are specific to this temporary registry. Compare them with the HTTP probe output below.

```json
{
  "baseline": {
    "metrics": {
      "mae": 53.712072048353825,
      "p95_abs_error": 223.49628846710274,
      "samples": 120
    },
    "run_id": "da691d2888fa4bdd85e4d6760c6270b9",
    "version": 1
  },
  "candidate": {
    "metrics": {
      "mae": 1.2954016550561038,
      "p95_abs_error": 3.0894122204854506,
      "samples": 120
    },
    "run_id": "589e5dfeb04347b2bc14fbe0dcf13534",
    "version": 2
  }
}
```

## Isolation check

During the failed rollout, the Deployment temporarily had three Pods. Both existing replicas were ready. The new one was alive and could answer HTTP requests, but its model was missing.

| Model pin | Pods | Ready Service endpoints | GET /livez | GET /readyz | POST /predict |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2 | 2 | 2 | 200 | 200 | 200 |
| 9999 | 1 | 0 | 200 | 503 | 503 |

The [runner](../drill.py) required `Progressing=False` with reason `ProgressDeadlineExceeded`, two available replicas and one updated replica. It compared the ready addresses in EndpointSlices with the ready v2 Pod IPs. The [probe](../app/probe.py) contacted the rejected Pod by IP to check the three HTTP responses independently of Service routing.

## Selected lines from the run

```text
Ran 22 tests in 0.610s
OK
PASS v1 baseline run_id=da691d2888fa4bdd85e4d6760c6270b9 service=12/12 seconds=99.006 live/ready=200/200 invalid=422
PASS v2 candidate run_id=589e5dfeb04347b2bc14fbe0dcf13534 service=12/12 seconds=90.414 live/ready=200/200 invalid=422
error: deployment "batch-api" exceeded its progress deadline
Verified stalled update and exactly two ready v2 endpoints
PASS v2 candidate run_id=589e5dfeb04347b2bc14fbe0dcf13534 service=12/12 seconds=90.414 live/ready=200/200 invalid=422 unready=200/503/503
deployment.apps/batch-api rolled back
PASS v2 candidate run_id=589e5dfeb04347b2bc14fbe0dcf13534 service=12/12 seconds=90.414 live/ready=200/200 invalid=422
PASS: versions 1 -> 2 -> refused 9999 -> restored 2
```

Each stage used 12 fresh connections for the same valid payload. The checks compared the model kind, numeric version, MLflow run ID and estimate to within 0.001 seconds. A separate request with zero workers returned 422 at every stage. No probe batch needed a retry.

The runner exited with code 0 and removed its cluster and temporary image tags. This is a local functional check on synthetic data. It does not measure continuous availability during transitions.
