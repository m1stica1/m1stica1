# Checkout monitoring with Prometheus and Grafana

A checkout service can answer every health probe while customers see errors.
This lab reproduces that failure and a separate loss of monitoring coverage.
Prometheus discovers the target from a file, scrapes every five seconds and
evaluates two alerts. Grafana provisions a [seven-panel dashboard](grafana/dashboards/checkout.json)
with traffic, 5xx share, p95 latency, scrape health and alert history.

![Observed 5xx share rising from 1% to 10% and p95 from 100 ms to 1 s after a separate target outage.](evidence/incident.svg)

[Recorded samples](evidence/observations.csv) · [Alert rules](prometheus/rules.yml) · [Rule tests](prometheus/rules.test.yml) · [Runbook](#runbook)

**Verified in Docker.** The [container drill](evidence/docker.md) uses Terraform
in a separate container and checks both alerts through recovery.

## Run with Docker Compose

Start at the root of the cloned repository. Use a local Docker Engine with Linux
containers, Docker Compose v2 or newer and free ports 3000 and 9090. The first
run pulls images. No cloud account or API keys are required.

```sh
cd prometheus-grafana
docker compose config --quiet
docker compose up --build -d
docker compose ps
```

Open [Checkout reliability](http://127.0.0.1:3000/d/checkout-reliability/checkout-reliability)
or [Prometheus alerts](http://127.0.0.1:9090/alerts). Grafana allows anonymous
viewing. Both published ports bind to loopback. Keep this disposable stack local.

Run `python tests/check_stack.py` with Python 3.12 to check the provisioned
dashboard, rule health and all eight panel queries through Grafana. The check
waits up to 120 seconds for startup. Run it with the checkout target enabled.

### What changes during the demo?

The [Python exporter](demo/app.py) models 100 requests per second using elapsed
time. Scrapes read cumulative counters and histogram buckets. The exporter
does not send requests to a real store.

| Time since exporter start | 5xx share | p95 | Expected behavior |
| --- | ---: | ---: | --- |
| 0–120 s | 1% | 100 ms | Rates stabilize after the initial scrapes |
| 120–210 s | 10% | 1 s | Error alert becomes pending and then fires |
| 210–300 s | 1% | 100 ms | Both metrics recover and the alert clears |

The cycle repeats every five minutes. Metrics use a trailing 30-second window,
so panel values change gradually. The chart above shows a local run with an
extra discovery outage. The default demo only simulates the error spike.

## Use Terraform discovery

The default [target file](prometheus/discovery/targets.json) works by itself.
To use the [Terraform lab](../terraform-discovery/) instead, start here in
`prometheus-grafana/`. Review the Terraform plan before approving.

```sh
terraform -chdir=../terraform-discovery init
terraform -chdir=../terraform-discovery apply
```

In Bash, run `export DISCOVERY_DIR=../terraform-discovery/generated`.
In PowerShell, run `$env:DISCOVERY_DIR = '../terraform-discovery/generated'`.
Then run `docker compose up --build -d`. Compose mounts the directory
read-only. [File discovery](https://prometheus.io/docs/guides/file-sd/) picks
up later changes without a Prometheus restart.

For a missing-target drill, use a fresh lab checkout without custom variables.
From `prometheus-grafana/` run the following commands, allowing at least
45 seconds between applies. Check the [targets page](http://127.0.0.1:9090/targets)
and wait for `CheckoutUnavailable` to fire before restoring the default.

```sh
terraform -chdir=../terraform-discovery apply '-var=catalog={}'
# Restore the default catalog after observing the alert.
terraform -chdir=../terraform-discovery apply
```

Once both incidents have cleared, run `python tests/observe.py --minutes 15`.
The [history check](tests/observe.py) returns 0 only if it finds both alert
episodes in that window. Allow a full five-minute cycle after restoring
discovery.

## Runbook

| Alert | Condition | First checks |
| --- | --- | --- |
| `CheckoutHighErrorRate` | 5xx share above 5% for 20 s at ≥10 requests/s | Check scrape health and p95. Compare the start time with the synthetic incident window. Verify recovery after the rolling window clears. |
| `CheckoutUnavailable` | No successful lab checkout scrape for 20 s | Check discovery labels and the target address. If the target exists, inspect exporter health and `docker compose logs demo`. If missing, inspect the Terraform catalog and plan. |

A quiet alert history alone cannot prove service health. Check traffic and
scrape coverage too. These alerts stay within Prometheus. No notifications
are sent.

## Verification

Run the following from `prometheus-grafana/` with Python and `promtool`.

```sh
python -m unittest discover -s tests -v
promtool check config prometheus/prometheus.yml
promtool test rules prometheus/rules.test.yml
```

- Python 3.12.16 passed [7 exporter tests](tests/test_app.py). Prometheus 3.17.0 passed [5 rule scenarios](prometheus/rules.test.yml), including threshold boundaries, low traffic, disappearing targets, histogram interpolation and a counter reset.
- A native Windows run used Terraform 1.12.2 and a loopback exporter address instead of Docker DNS. Removing and restoring the target triggered and cleared the availability alert. During the subsequent spike the error alert fired while scrape health stayed up. The CSV records samples roughly every five seconds. Blank metric cells indicate unavailable samples. Blank alert columns mean no active state was observed.
- Grafana 13.4.1 loaded the [provisioning files](grafana/provisioning/). The [live check](tests/check_stack.py) passed during the incident and after recovery. The [Docker run](evidence/docker.md) verified the Terraform path, the live dashboard queries and alert transitions using the service name `demo:8000`.

## Cleanup

Run `docker compose down -v` in this disposable lab to remove its containers
and volumes. If you used Terraform, review and run
`terraform -chdir=../terraform-discovery destroy` to remove its generated file.
Unset `DISCOVERY_DIR` before returning to the bundled target.

AI-assisted learning project using synthetic traffic and disposable local state.
