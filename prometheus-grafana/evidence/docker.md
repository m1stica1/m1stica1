# Checkout drill in Linux containers

Local acceptance run on 2026-12-27 with Docker Engine 29.9.2, Terraform
1.12.2, hashicorp/local 2.9.1, Prometheus 3.17.0, Grafana 13.4.1 and Python
3.12.16. All three long-running services ran in Docker. Terraform ran as
short-lived containers using the shared project directory.

## Observations

| Stage | Evidence |
| --- | --- |
| Terraform apply | One discovery group for `demo:8000`, labelled `service=checkout` and `environment=lab`. Follow-up plan returned 0. |
| Discovery outage | Applying an empty catalog removed the target. `CheckoutUnavailable` went pending, fired and cleared after the default catalog was applied again. The same Prometheus container kept running with zero restarts. |
| Synthetic 5xx spike | Grafana returned 100 requests/s, a 10% 5xx share and 1 s p95 with scrape health 1. `CheckoutHighErrorRate` fired while the target was healthy. |
| Recovery | The same queries returned 100 requests/s, 1% 5xx and 100 ms p95. Both alerts were inactive. |

The [Grafana smoke test](../tests/check_stack.py) checked seven panels, five
rules and eight queries. The [history test](../tests/observe.py) confirmed
both alert episodes from actual Prometheus range queries.

```text
PASS 7 panels, 5 rules, 8 queries
PASS CheckoutHighErrorRate pending=4 firing=14 matched=14 recovered
PASS CheckoutUnavailable pending=4 firing=3 matched=3 recovered
```

The history counts are five-second samples from one run. Timing relative to
the scrape interval can change the counts. A passing episode requires a
pending state, a matching firing sample and a later recovery.

## Repeat with Docker and PowerShell

Start in a fresh clone with Docker running. Review the proposed changes before
approving each apply. The service ports must be free. Python 3.12 on the host
is only needed for the two verification scripts.

```powershell
cd terraform-discovery
docker compose run --rm terraform init -lockfile=readonly
docker compose run --rm terraform test
docker compose run --rm terraform apply
docker compose run --rm terraform plan -detailed-exitcode

cd ../prometheus-grafana
$env:DISCOVERY_DIR = '../terraform-discovery/generated'
docker compose up --build -d
python tests/check_stack.py
```

Run the following command and wait until [Prometheus](http://127.0.0.1:9090/alerts)
shows `CheckoutUnavailable` firing. Keep this interruption confined to the lab.

```powershell
docker compose -f ../terraform-discovery/compose.yaml run --rm terraform apply '-var=catalog={}'
```

Restore checkout, then wait for a full synthetic incident and recovery. The
five-minute cycle repeats, so allow up to six minutes with the target enabled.

```powershell
docker compose -f ../terraform-discovery/compose.yaml run --rm terraform apply
python tests/check_stack.py
python tests/observe.py --minutes 15
```

After the drill, `docker compose down -v` removes the disposable monitoring
stack. Run `docker compose -f ../terraform-discovery/compose.yaml run --rm terraform destroy`
to remove the generated file and `docker compose -f ../terraform-discovery/compose.yaml down`
to release the Terraform project network. Unset `DISCOVERY_DIR` before using
the bundled discovery file again.
