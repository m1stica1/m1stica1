![Nikita Chistyakov — DevOps, infrastructure and systems administration](https://raw.githubusercontent.com/m1stica1/m1stica1/main/assets/infrastructure.svg)

I'm **Nikita**, a systems administrator with **3+ years in IT**. I manage Linux systems, troubleshoot networks and automate routine operations. I also configure GitLab CI/CD and Kubernetes.

[Connect on LinkedIn](https://www.linkedin.com/in/nikita-chistyakov-devops/) · Open to relocation for **DevOps, infrastructure and Linux systems roles**.

## Featured Projects

<!-- ci:summary:start -->

**12 of 12 jobs passed** across six projects. The table shows the latest successful test runs on `main` (UTC). [Updated hourly](https://github.com/m1stica1/m1stica1/actions/workflows/profile-results.yml).

| Project | Verified result | GitHub Actions |
| --- | --- | --- |
| [Enterprise Network Lab](https://github.com/m1stica1/enterprise-network-lab) | **17 tests passed.** Both branches reached the service via the backup ISP in **0.690 s**. | [Run #3](https://github.com/m1stica1/enterprise-network-lab/actions/runs/52918460776)<br>2026-12-31 |
| [Kubernetes Rollout Lab](https://github.com/m1stica1/kubernetes-rollout-lab) | **180 tests passed.** The Service handled **413698 requests with 0 errors** at 4999.81 requests/s from the first valid v1 through rollback. | [Run #45](https://github.com/m1stica1/kubernetes-rollout-lab/actions/runs/53222862038)<br>2027-01-02 |
| [DevOps Release Lab](https://github.com/m1stica1/devops-release-lab) | **6 tests passed.** HTTP 503 blocked v3. Rollback restored v1. | [Run #5](https://github.com/m1stica1/devops-release-lab/actions/runs/52918305014)<br>2026-12-31 |
| [Ansible Config Lab](https://github.com/m1stica1/ansible-config-lab) | **3 scenarios passed** with 1 reload. Reapplying v2 changed nothing. | [Run #5](https://github.com/m1stica1/ansible-config-lab/actions/runs/52918469615)<br>2026-12-31 |
| [Helper for SysAdmins](https://github.com/m1stica1/Helper-for-SysAdmins) | **40 tests passed** in each of 3 Python environments. Chromium verified filtered exports. | [Run #6](https://github.com/m1stica1/Helper-for-SysAdmins/actions/runs/52918473329)<br>2026-12-31 |
| [Terraform Infrastructure Lab](https://github.com/m1stica1/terraform-infrastructure-lab) | With one replica offline, the other returned **HTTP 200 for 20/20 requests**. | [Run #3](https://github.com/m1stica1/terraform-infrastructure-lab/actions/runs/52918461493)<br>2026-12-31 |

<!-- ci:summary:end -->

[Architecture and tests](#architecture-and-tests) · [More labs](#more-labs) · [Tools I use](#tools-i-use)

## Architecture and tests

Expand a topic to see the architecture, test logs and code. I built these labs with AI assistance.

<details>
<summary><a name="networking--netdevops"></a><strong>Networking &amp; NetDevOps</strong> · Containerlab, FRRouting and WireGuard</summary>

### [Enterprise Network Lab](https://github.com/m1stica1/enterprise-network-lab)

I built an eight-node network in Containerlab to test how two branches reach headquarters (HQ) during outages. FRRouting runs OSPF over three WireGuard tunnels and uses eBGP to choose between two providers. A Python script simulates outages and checks routes and HTTP responses.

[![Network topology showing two providers at HQ and three WireGuard tunnels connecting HQ, West and East](https://raw.githubusercontent.com/m1stica1/enterprise-network-lab/c79928afe900f1e7b69cb448acadc52ce9942455/diagrams/topology.svg)](https://github.com/m1stica1/enterprise-network-lab/blob/c79928afe900f1e7b69cb448acadc52ce9942455/diagrams/topology.svg)

<!-- ci:enterprise-network-lab:start -->

| Simulated outage | Result from the [GitHub Actions failover drill](https://github.com/m1stica1/enterprise-network-lab/actions/runs/52918460776/job/163832688938) |
| --- | --- |
| Direct link from West to HQ | OSPF rerouted traffic through East. The test confirmed the new path and an HTTP response in **3.763 s**. West lost 17 of 60 pings. The longest gap between replies was **3.746 s**. |
| Primary provider | In **0.690 s**, the test verified new HTTP connections from both branches through ISP 2 with the expected SNAT address `192.0.2.5`. |
| Both providers | The external route disappeared. **Both branches still reached the HQ portal.** |

The [policy job](https://github.com/m1stica1/enterprise-network-lab/actions/runs/52918460776/job/163832590594) passed **17 Python tests** and validated 6 alert rules. The live drill checked 10 dashboard queries before and after the outages.

<!-- ci:enterprise-network-lab:end -->

[Failover script](https://github.com/m1stica1/enterprise-network-lab/blob/ebb8fdc842df914e63dc3e1e41af8fce50d6ff88/scripts/drills.py) · [Ansible audit](https://github.com/m1stica1/enterprise-network-lab/tree/main/ansible#local-acceptance) · [Local test results](https://github.com/m1stica1/enterprise-network-lab/tree/main/evidence)

</details>

<details>
<summary><a name="kubernetes"></a><strong>Kubernetes</strong> · Readiness probes, Service routing and rollback</summary>

### [Kubernetes Rollout Lab](https://github.com/m1stica1/kubernetes-rollout-lab)

What happens when a new Pod starts but fails its readiness probe? I rolled out three versions of an HTTP service in a local **kind** cluster and compared direct requests to the candidate Pod with requests through the ClusterIP Service.

[![The client reaches two ready v2 Pods through the Service. A separate direct request to the unready v3 Pod returns HTTP 503.](https://raw.githubusercontent.com/m1stica1/m1stica1/main/assets/kubernetes-rollout.svg)](https://github.com/m1stica1/m1stica1/blob/main/assets/kubernetes-rollout.svg)

<!-- ci:kubernetes-rollout-lab:start -->

The [test job](https://github.com/m1stica1/kubernetes-rollout-lab/actions/runs/53222862038/job/164817463278) passed the Bash syntax check and **180 tests**. The [live kind job](https://github.com/m1stica1/kubernetes-rollout-lab/actions/runs/53222862038/job/164817570449) verified **48/48 Service requests** across four phases on Kubernetes 1.37.0. When v3 returned **HTTP 503**, the Service kept routing to v2.

The continuous test targeted 5000 requests per second and averaged **4999.81 requests/s** after startup. It counted 14270 cold-start attempts separately. From the first valid v1 response through rollback, **413698 requests** completed in 82.743 s with **0 errors** and **1 ms p95 latency**. The longest gap between request starts across the run was 3 ms. The table below records a separate local run.

<!-- ci:kubernetes-rollout-lab:end -->

| Rollout phase | Observed result in the [local kind cluster](https://github.com/m1stica1/kubernetes-rollout-lab/blob/36273acfa8eef96488018652464befccf2568b30/evidence/2026-12-27-kind-run.md) |
| --- | --- |
| Deploy v1 | Both replicas became ready. **12/12** Service requests returned v1. |
| Update to v2 | The rollout completed. **12/12** Service requests returned v2. |
| Introduce unhealthy v3 | The running v3 Pod returned **HTTP 503** on `/healthz`. EndpointSlice data showed only the two v2 Pods were ready. **12/12** Service requests still returned v2. |
| Roll back to v2 | After the rollout exceeded its progress deadline, the script ran `kubectl rollout undo` to restore the v2 image. **12/12** requests returned v2. |

[Run the checks locally](https://github.com/m1stica1/kubernetes-rollout-lab/blob/ce00a47cd76af45cc38ebd8a0d1507211c3c1413/README.md#verify-without-kubernetes) · [Deployment and Service](https://github.com/m1stica1/kubernetes-rollout-lab/blob/3c2e95b91dbcc6b288e190729a39ba1f73294833/manifests/workload.yaml) · [Rollout script](https://github.com/m1stica1/kubernetes-rollout-lab/blob/3c2e95b91dbcc6b288e190729a39ba1f73294833/scripts/rollout.sh#L40-L65) · [Local kind log](https://github.com/m1stica1/kubernetes-rollout-lab/blob/36273acfa8eef96488018652464befccf2568b30/evidence/2026-12-27-kind-run.md#sanitized-stdout-excerpt)

</details>

<details>
<summary><a name="cicd"></a><strong>CI/CD</strong> · Release promotion and rollback with HTTP health checks</summary>

### [DevOps Release Lab](https://github.com/m1stica1/devops-release-lab)

I built a Python tool that switches release manifests without restarting the HTTP service. It starts a temporary local server for each candidate and checks `/healthz`. The tool atomically replaces `active.json` only if the probe returns HTTP 200 with the expected version and healthy status.

[![New releases and rollbacks use the same HTTP health check. A successful check updates the active manifest. A failed check leaves both manifests unchanged.](https://raw.githubusercontent.com/m1stica1/m1stica1/main/assets/devops-release.svg)](https://github.com/m1stica1/m1stica1/blob/main/assets/devops-release.svg)

| Release scenario | Observed result |
| --- | --- |
| Promote v1 → v2 | The running service switched from v1 to v2 and returned **HTTP 200**. |
| Reject unhealthy v3 | The candidate returned **HTTP 503**. The live service kept serving **v2**. Both manifest files stayed byte-for-byte unchanged. |
| Retry v2 | Repeating the promotion preserved v1 as the rollback target. |
| Roll back to v1 | `python release.py rollback` checked v1 through the same HTTP probe. The live service returned **HTTP 200** for v1. |

<!-- ci:devops-release-lab:start -->

The [GitHub Actions release job](https://github.com/m1stica1/devops-release-lab/actions/runs/52918305014/job/163832078477) passed **all 6 tests**. The integration test kept one HTTP service running through promotion, rejection and rollback.

<!-- ci:devops-release-lab:end -->

The local run passed **6 tests** on Windows and Linux.

[Release logic](https://github.com/m1stica1/devops-release-lab/blob/b001c11deee284a71d91490cdf8db416ec3303f2/release.py#L52-L78) · [HTTP integration test](https://github.com/m1stica1/devops-release-lab/blob/b001c11deee284a71d91490cdf8db416ec3303f2/tests/test_release.py#L44-L58) · [GitHub Actions workflow](https://github.com/m1stica1/devops-release-lab/blob/b001c11deee284a71d91490cdf8db416ec3303f2/.github/workflows/ci.yml) · [GitLab CI configuration](https://github.com/m1stica1/devops-release-lab/blob/b001c11deee284a71d91490cdf8db416ec3303f2/.gitlab-ci.yml)

</details>

<details>
<summary><a name="configuration-management"></a><strong>Configuration Management</strong> · Ansible validation and idempotence</summary>

### [Ansible Config Lab](https://github.com/m1stica1/ansible-config-lab)

I wrote an Ansible playbook for a Python HTTP service that keeps its configuration in memory. The playbook validates the candidate before replacing `active.json`. Only a file change triggers `POST /reload`. The playbook then checks `GET /health` to confirm the service loaded the expected revision and message.

[![Ansible validates the candidate and notifies the reload handler only when the file changes. The HTTP service reports its in-memory configuration through GET /health.](https://raw.githubusercontent.com/m1stica1/m1stica1/main/assets/ansible-config.svg)](https://github.com/m1stica1/m1stica1/blob/main/assets/ansible-config.svg)

| Configuration change | Observed result |
| --- | --- |
| Upgrade v1 → v2 | Ansible reported `changed=2` for the file update and the handler. The service loaded v2. |
| Apply v2 again | Ansible reported `changed=0`. The handler did not run again. |
| Submit an invalid revision | Validation failed as expected. The active file stayed byte-for-byte unchanged and `/health` still returned v2. |

<!-- ci:ansible-config-lab:start -->

The [GitHub Actions acceptance job](https://github.com/m1stica1/ansible-config-lab/actions/runs/52918469615/job/163832619978) passed the syntax check and **all 3 scenarios** with ansible-core 2.20.12. The suite recorded **1 reload**.

<!-- ci:ansible-config-lab:end -->

The local acceptance suite also recorded **one reload**.

[Playbook and handler](https://github.com/m1stica1/ansible-config-lab/blob/660c78558ec0bd2591be227e59b2906a7ff986b5/deploy.yml#L19-L46) · [HTTP service](https://github.com/m1stica1/ansible-config-lab/blob/660c78558ec0bd2591be227e59b2906a7ff986b5/tools/lab.py#L42-L81) · [Acceptance tests](https://github.com/m1stica1/ansible-config-lab/blob/660c78558ec0bd2591be227e59b2906a7ff986b5/tools/acceptance.py#L48-L65)

</details>

<details>
<summary><a name="system-administration"></a><strong>System Administration</strong> · Python inventory API and atomic file updates</summary>

### [Helper for SysAdmins](https://github.com/m1stica1/Helper-for-SysAdmins)

I built a local web app to track devices, owners and locations. Administrators can add a device by hand, review its history and export a filtered inventory as CSV or JSON. The browser communicates with a Python API over loopback.

[![The browser exchanges JSON with a local Python API. The API checks for conflicting edits and saves each update by atomically replacing a JSON file.](https://raw.githubusercontent.com/m1stica1/m1stica1/main/assets/helper-sysadmins.svg)](https://github.com/m1stica1/m1stica1/blob/main/assets/helper-sysadmins.svg)

| Test with synthetic data | Observed result |
| --- | --- |
| [Same MAC, new IP](https://github.com/m1stica1/Helper-for-SysAdmins/blob/284bf3f4ebba51c89544d899acfdff0c0109dba4/tests/test_inventory.py#L27-L38) | The printer kept its name, owner and notes in a single record across both observations. |
| [Conflicting edits](https://github.com/m1stica1/Helper-for-SysAdmins/blob/284bf3f4ebba51c89544d899acfdff0c0109dba4/tests/test_api.py#L71-L78) | The API returned **HTTP 409** for a stale edit and preserved the newer owner. |
| [Concurrent writes](https://github.com/m1stica1/Helper-for-SysAdmins/blob/284bf3f4ebba51c89544d899acfdff0c0109dba4/tests/test_storage.py#L91-L102) | Eight worker threads added **24 history entries**. Each appeared exactly once. |
| [Simulated write failures](https://github.com/m1stica1/Helper-for-SysAdmins/blob/284bf3f4ebba51c89544d899acfdff0c0109dba4/tests/test_storage.py#L73-L84) | When `fsync` or `os.replace` failed, the original file stayed byte-for-byte unchanged. No temporary files remained. |

<!-- ci:Helper-for-SysAdmins:start -->

All **40 Python tests** passed on [Ubuntu 26.04 with Python 3.10.22](https://github.com/m1stica1/Helper-for-SysAdmins/actions/runs/52918473329/job/163832632315), [Windows Server 2025 with Python 3.12.10](https://github.com/m1stica1/Helper-for-SysAdmins/actions/runs/52918473329/job/163832632014) and [Ubuntu 26.04 with Python 3.14.11](https://github.com/m1stica1/Helper-for-SysAdmins/actions/runs/52918473329/job/163832632452). A separate [Chromium test](https://github.com/m1stica1/Helper-for-SysAdmins/actions/runs/52918473329/job/163832632398) confirmed that edits survived a page reload and both exports contained only the matching device.

<!-- ci:Helper-for-SysAdmins:end -->

[Try the demo](https://github.com/m1stica1/Helper-for-SysAdmins#try-it-with-sample-data) · [Inventory logic](https://github.com/m1stica1/Helper-for-SysAdmins/blob/284bf3f4ebba51c89544d899acfdff0c0109dba4/inventory.py) · [Browser test](https://github.com/m1stica1/Helper-for-SysAdmins/blob/284bf3f4ebba51c89544d899acfdff0c0109dba4/tests/browser.cjs#L38-L80)

</details>

<details>
<summary><a name="infrastructure-as-code"></a><strong>Infrastructure as Code</strong> · Terraform, Ansible and PostgreSQL recovery</summary>

### [Terraform Infrastructure Lab](https://github.com/m1stica1/terraform-infrastructure-lab)

I built two reusable Terraform modules to deploy an order service in **dev, stage and prod** on one Docker host. Each environment has its own state, networks and volumes. Ansible checks the Nginx configuration before reloading the proxy.

[![Dev infrastructure on one Docker host. Nginx routes requests to two Python replicas that read from PostgreSQL on an internal network. Prometheus feeds Grafana and Alertmanager.](https://raw.githubusercontent.com/m1stica1/terraform-infrastructure-lab/9d78925a85bc6a6077861fc7c8a21ad158fcb942/diagrams/topology.svg)](https://github.com/m1stica1/terraform-infrastructure-lab/blob/9d78925a85bc6a6077861fc7c8a21ad158fcb942/diagrams/topology.svg)

<!-- ci:terraform-infrastructure-lab:start -->

The [GitHub Actions validation job](https://github.com/m1stica1/terraform-infrastructure-lab/actions/runs/52918461493/job/163832591784) passed **7 Terraform tests**, **35 Checkov checks** and **5 Python tests**. The [recovery job](https://github.com/m1stica1/terraform-infrastructure-lab/actions/runs/52918461493/job/163832835763) deployed `dev`, ran the following checks and verified cleanup.

| Test | Observed result |
| --- | --- |
| Stop one replica | The remaining replica served **20 of 20 requests with HTTP 200**. Alertmanager reported the outage and recovery. |
| Change a restart policy and delete a replica | Terraform corrected the policy in place and recreated only the missing replica. |
| Scale 2 → 3 → 2 replicas | Terraform added and removed only the third replica. Nginx and PostgreSQL kept their container IDs. |
| Restore a PostgreSQL order | The recovery script restored order `2` from backup and preserved order `9001`, which arrived after the backup. |
| Check idempotence | The final Terraform plan showed **no changes**. A second Ansible run reported `changed=0`. |

<!-- ci:terraform-infrastructure-lab:end -->

[Terraform modules](https://github.com/m1stica1/terraform-infrastructure-lab/tree/9bf2305a3cfa8ba940dbab93f1aa48aa000e9c8f/infra/modules) · [Local drill results](https://github.com/m1stica1/terraform-infrastructure-lab/blob/9d78925a85bc6a6077861fc7c8a21ad158fcb942/evidence/drill.json) · [Local environment isolation test](https://github.com/m1stica1/terraform-infrastructure-lab/blob/9d78925a85bc6a6077861fc7c8a21ad158fcb942/evidence/profiles.json)

</details>

## More labs

<details>
<summary><a name="infrastructure-and-observability"></a><strong>Infrastructure and observability</strong> · Terraform service discovery and Prometheus alerts</summary>

### [Terraform Service Discovery](https://github.com/m1stica1/m1stica1/tree/main/terraform-discovery)

A Terraform module turns a service catalog into Prometheus scrape targets. When a manual edit removes checkout, the next plan detects drift. Applying the plan restores the file byte for byte.

[Module](https://github.com/m1stica1/m1stica1/blob/main/terraform-discovery/modules/discovery/main.tf) · [Drift recovery](https://github.com/m1stica1/m1stica1/tree/main/terraform-discovery#drift-recovery) · [7 Terraform tests](https://github.com/m1stica1/m1stica1/blob/main/terraform-discovery/tests/catalog.tftest.hcl)

### [Checkout Monitoring · Prometheus & Grafana](https://github.com/m1stica1/m1stica1/tree/main/prometheus-grafana)

The service stays reachable while simulated **5xx errors climb from 1% to 10%** and p95 latency rises from 100 ms to 1 s. The dashboard distinguishes this failure from a missing scrape target. Run it on its own or connect the Terraform catalog.

[Docker acceptance run](https://github.com/m1stica1/m1stica1/blob/main/prometheus-grafana/evidence/docker.md) · [Dashboard](https://github.com/m1stica1/m1stica1/blob/main/prometheus-grafana/grafana/dashboards/checkout.json) · [Alert rules](https://github.com/m1stica1/m1stica1/blob/main/prometheus-grafana/prometheus/rules.yml) · [Check alert recovery](https://github.com/m1stica1/m1stica1/blob/main/prometheus-grafana/tests/observe.py)

</details>

<details>
<summary><a name="reliability-labs"></a><strong>Reliability labs</strong> · SLO incident replay and SQLite recovery</summary>

### [SLO Incident Replay](https://github.com/m1stica1/m1stica1/tree/main/slo-replay)

The replay checks **150,000 simulated requests** against a 99.9% availability target. The alert fires at minute 69 when both the 5-minute and 60-minute burn rates are above the threshold. It clears at minute 80 as the shorter window recovers.

[Timeline and demo](https://github.com/m1stica1/m1stica1/tree/main/slo-replay#slo-incident-replay) · [Alert logic](https://github.com/m1stica1/m1stica1/blob/1b60cdf263366827a9f94fbb397f75b20f7eb200/slo-replay/replay.py#L59-L90) · [11 tests](https://github.com/m1stica1/m1stica1/blob/main/slo-replay/tests/test_replay.py) · [Runbook](https://github.com/m1stica1/m1stica1/tree/main/slo-replay#operator-runbook)

### [SQLite Restore Drill](https://github.com/m1stica1/m1stica1/tree/main/restore-drill)

Can a backup pass an integrity check and still be wrong? A **one-cent discrepancy** slips past SQLite's check. The drill catches it by adding up the line items, restores the previous snapshot and reports one missing order.

[Recovery scenarios](https://github.com/m1stica1/m1stica1/tree/main/restore-drill#run-the-drill) · [Validation and fallback](https://github.com/m1stica1/m1stica1/blob/9509804f7deee8d9358df2d38fafb0547172bf14/restore-drill/drill.py#L47-L86) · [8 tests](https://github.com/m1stica1/m1stica1/blob/main/restore-drill/tests/test_drill.py) · [Runbook](https://github.com/m1stica1/m1stica1/tree/main/restore-drill#recovery-runbook)

<details>
<summary>Run SLO Replay and SQLite Restore locally with Python 3.12</summary>

The demos use synthetic data and the Python standard library. SQLite 3.37+ is required for the restore drill.

```sh
git clone --depth 1 https://github.com/m1stica1/m1stica1.git
cd m1stica1
python slo-replay/replay.py
python restore-drill/drill.py --scenario mismatch
```

</details>

</details>

<details>
<summary><a name="mlops"></a><strong>MLOps</strong> · Model releases with MLflow, Kubernetes and n8n</summary>

### [Batch Completion Time · MLflow, FastAPI & Kubernetes](https://github.com/m1stica1/m1stica1/tree/main/mlflow-k8s)

A Kubernetes Job trains two models on synthetic batch data and registers them in MLflow. Prometheus and Grafana track model readiness and FastAPI health. Adding the Pod name to Alertmanager’s grouping key cut Telegram notifications **from three to two** in a two-minute failure drill. Both v2 replicas kept serving throughout.

[Telegram retest](https://github.com/m1stica1/m1stica1/blob/main/mlflow-k8s/evidence/notifications.md#regression-test-for-a-replayed-resolution) · [Monitoring results](https://github.com/m1stica1/m1stica1/blob/main/mlflow-k8s/evidence/monitoring.md) · [Grafana dashboard](https://github.com/m1stica1/m1stica1/blob/main/mlflow-k8s/monitoring/batch.json) · [Alert rules](https://github.com/m1stica1/m1stica1/blob/main/mlflow-k8s/monitoring/rules.yml) · [MLflow registry](https://github.com/m1stica1/m1stica1/blob/main/mlflow-k8s/app/registry.py)

### [Model Releases · n8n & MLOps](https://github.com/m1stica1/m1stica1/tree/main/n8n-mlops)

An n8n workflow compares service load forecasts on 192 held-out synthetic observations. It promotes a regression that reduces mean absolute error by **54.25%**, rejects a weaker model and verifies the active forecast. The final check rolls back to the baseline.

[Workflow](https://github.com/m1stica1/m1stica1/blob/main/n8n-mlops/workflow.json) · [Training code](https://github.com/m1stica1/m1stica1/blob/main/n8n-mlops/service/model.py) · [Release decisions](https://github.com/m1stica1/m1stica1/blob/main/n8n-mlops/evidence/release.json) · [Registry tests](https://github.com/m1stica1/m1stica1/blob/main/n8n-mlops/tests/test_registry.py)

</details>

## Tools I use

- **Systems** · Ubuntu, Debian, Windows Server, Active Directory
- **Networking** · SSH, DNS, VPN, VLANs, MikroTik
- **Automation** · Python, Bash, Ansible, REST APIs, n8n
- **Delivery** · Git, GitHub Actions, GitLab CI/CD, Docker, Docker Compose, Kubernetes
- **Operations** · Nginx, PostgreSQL, monitoring, alerting and incident troubleshooting

In my labs I use **Terraform, Prometheus and Grafana** for service discovery and observability. I also work with **MLflow and FastAPI** to test model releases on Kubernetes and study DevSecOps.

[Back to featured projects](#featured-projects) · [Connect on LinkedIn](https://www.linkedin.com/in/nikita-chistyakov-devops/)
