# Batch completion time · MLflow, FastAPI & Kubernetes

What happens to predictions when a release points to a missing model? This lab trains two regressions, deploys each by its MLflow version, then requests version **9999**. The new Pod stays alive but fails readiness. The Kubernetes Service keeps its two healthy v2 endpoints until the script rolls back the Deployment.

![Four rollout stages. All 48 sampled predictions matched their expected model and value.](evidence/rollout.svg)

[Run the drill](#run-the-drill) · [Grafana dashboard](monitoring/batch.json) · [Monitoring results](evidence/monitoring.md) · [Rollout logs](evidence/acceptance.md) · [Kubernetes manifests](k8s/)

## From a training run to a prediction

1. A [Kubernetes Job](k8s/train.yaml) trains on 480 simulated batch submissions and scores the following 120. The target is elapsed time from submission to completion, including queueing.
2. [Training](app/train.py) logs parameters, metrics and JSON coefficients to [MLflow](k8s/tracking.yaml). The baseline becomes version 1 of `batch-completion-seconds`. Version 2 must cover all 120 jobs, reduce mean absolute error by at least 20% and keep the 95th percentile of absolute error at or below 10 seconds.
3. Each [FastAPI worker](app/api.py) loads its pinned `MODEL_VERSION` once at startup. The [registry client](app/registry.py) checks the version status, finished run, artifact source, SHA-256 tag and coefficient schema. Requests cannot select a model. Each prediction includes the version and run ID.
4. The [Deployment](k8s/serve.yaml) runs two replicas with `maxUnavailable: 0` and `maxSurge: 1`. A separate [client Pod](app/probe.py) checks predictions through the Service and probes the rejected Pod directly. The script compares the Service's ready EndpointSlice addresses with the actual v2 Pod IPs before explicitly running `kubectl rollout undo`.

| MLflow version | Model inputs | Mean absolute error | p95 absolute error |
| --- | --- | ---: | ---: |
| 1 · baseline | Input size | 53.712 s | 223.496 s |
| 2 · candidate | Input size, MB per worker, worker count, queue depth | **1.295 s** | **3.089 s** |

The [data generator and least-squares fit](app/model.py) are deterministic. The candidate uses features closely related to the simulator's cost function, which explains the large improvement. These numbers describe the synthetic holdout only.

## Monitor inference with Prometheus and Grafana

[![Prometheus samples from the failed release and recovery](evidence/monitoring.svg)](evidence/monitoring.md)

The [FastAPI Service](k8s/serve.yaml) routes client requests to ready Pods. [Prometheus](monitoring/prometheus.yml) discovers each running API Pod in `batch-lab` and scrapes its `/metrics` endpoint every two seconds, including Pods that fail readiness. This lets you see a failed model load even when the Service is healthy.

| What the dashboard shows | How to read it |
| --- | --- |
| Scrape success, ready Pods, failed loads | A successful scrape means the process can report metrics. Check the separate model readiness signal to see whether it can predict. |
| Version timeline and ready replicas | Green means every reporting worker for that version loaded its model. Red identifies the failed pin. The replica chart counts workers with a loaded model. |
| Prediction traffic, HTTP status and 5xx | Only `POST /predict` contributes. Health checks and scrapes are excluded. The direct test against v9999 produces a deliberate 503. |
| API latency · p95 | Time to produce an HTTP response, estimated in milliseconds from histogram buckets across prediction requests. |
| Mean predicted completion time | Estimated batch runtime in seconds, averaged over successful predictions for each model version. Changes can come from the input mix. Measuring live accuracy would also require observed completion times. |

[Grafana](k8s/grafana.yaml) provisions the [data source](monitoring/datasource.yaml) and [10-panel dashboard](monitoring/batch.json) from ConfigMaps. Rates use a 20-second window. A [load generator](app/traffic.py) cycles through four workloads, sending roughly one to four valid requests per second alongside the four 12-request verification batches. The dashboard refreshes every five seconds.

### Respond to an alert

- **BatchModelLoadFailed** fires after six seconds with a reported model readiness of zero. Inspect the Pod and version labels, then check the version in MLflow and the worker startup logs. A missing artifact, invalid coefficients or a failed registry connection can all block readiness.
- **BatchReplicaShortage** fires after ten seconds with fewer than two reporting workers ready, including a complete loss of metrics. Check scrape targets and Pod health before diagnosing capacity. During a rejected rollout, preserve the two healthy replicas while fixing the pin.

The [alert rules](monitoring/rules.yml) run inside Prometheus. The local lab sends no external notifications. [Rule fixtures](monitoring/rules.test.yml) cover the failed update, reduced capacity, recovery and missing data.

## Run the drill

Use a local Docker Engine for **Linux amd64**, Python 3.12, [kind](https://kind.sigs.k8s.io/docs/user/quick-start/) and kubectl on your PATH. Docker must support `docker image save --platform linux/amd64`. The first run downloads images and Python dependencies. All application dependencies stay inside Docker.

```sh
git clone --depth 1 https://github.com/m1stica1/m1stica1.git
cd m1stica1/mlflow-k8s
python drill.py
```

[The runner](drill.py) runs 26 tests in a container without network access, creates a fresh single-node kind cluster with its own kubeconfig, loads the images and starts the drill in namespace `batch-lab`. It uses per-run image tags and fills in the image names in the manifests. All Services are internal. The runner also runs `promtool` and [checks every panel](app/observe.py) through Grafana's Prometheus proxy at each rollout stage.

**Expected failure during the third stage** — `deployment "batch-api" exceeded its progress deadline`. Allow about 45 seconds for this step. The script checks the Deployment condition, Pod state, ready endpoints and HTTP responses. A timeout alone cannot pass the test. Look for an exit code of zero and the final line below.

```text
PASS: versions 1 -> 2 -> refused 9999 -> restored 2
```

By default the cluster and temporary image tags are removed. To run just the tests, build the test stage from this directory.

```sh
docker build --target test -t batch-time:tests .
docker run --rm --network none batch-time:tests
```

## Inspect the live system

Run `python drill.py --keep` to leave the cluster and synthetic workload running. Replace `<config>` with the printed kubeconfig path and run each desired forward in a separate terminal.

```sh
kubectl --kubeconfig "<config>" -n batch-lab port-forward --address 127.0.0.1 svc/grafana 3001:3000
kubectl --kubeconfig "<config>" -n batch-lab port-forward --address 127.0.0.1 svc/prometheus 9091:9090
kubectl --kubeconfig "<config>" -n batch-lab port-forward --address 127.0.0.1 svc/mlflow 5000:5000
kubectl --kubeconfig "<config>" -n batch-lab port-forward --address 127.0.0.1 svc/batch-api 8000:8000
```

Open [Batch inference in Grafana](http://127.0.0.1:3001/d/batch-inference/batch-inference) and [Prometheus alerts](http://127.0.0.1:9091/alerts). For the rejected rollout, expand the five-minute time range to include the start of the drill. Prometheus retains up to two hours of samples in ephemeral storage. Grafana allows anonymous viewing, so keep the forwards on loopback.

Open [MLflow](http://127.0.0.1:5000) and compare the two runs in the `batch-time` experiment. In [FastAPI's interactive docs](http://127.0.0.1:8000/docs), try `POST /predict` with this body.

```json
{"input_mb": 2048, "workers": 4, "queue_depth": 3}
```

After rollback, expect `version` 2, `kind` `candidate`, `seconds` 90.414 and the candidate's MLflow `run_id`. Set `workers` to 0 to see HTTP 422. Stop the forwards, then use the exact `kind delete cluster` command printed by the runner.

## Operational boundaries

- MLflow uses SQLite and proxied artifacts on one Pod's `emptyDir`. Replacing that Pod loses the experiment. Start a fresh drill to recreate the registry. Keep this unauthenticated lab local.
- The model is a custom JSON artifact read by this service. The digest checks consistency with the trusted registry. A production release would also need independent artifact provenance, access control and durable storage.
- A failed startup leaves the worker unready until replacement. Fix the model pin or restore registry access and restart the affected Pods. Kubernetes reports the stalled rollout and the runner initiates the rollback.
- The four request batches sample stable points in the drill. They measure neither continuous uptime nor peak throughput.
