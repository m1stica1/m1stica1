# Verified GitHub Actions results

Each pinned lab publishes its own results. The [profile workflow](../../workflows/profile-results.yml) reads the six public snapshots every hour at minute 23 UTC. GitHub may delay scheduled runs. The workflow also runs when the profile README, the workflow or this directory changes on `main`.

| Repository | Test workflow | Evidence in addition to the job status |
| --- | --- | --- |
| [Enterprise Network Lab](https://github.com/m1stica1/enterprise-network-lab/actions/workflows/lab.yml) | Network lab | Policy tests, monitoring checks and the `failover-report` artifact |
| [Kubernetes Rollout Lab](https://github.com/m1stica1/kubernetes-rollout-lab/actions/workflows/checks.yml) | Kubernetes rollout checks | Bash and Python checks, continuous Service traffic in kind, EndpointSlice readiness, rollback and cleanup |
| [DevOps Release Lab](https://github.com/m1stica1/devops-release-lab/actions/workflows/ci.yml) | Local release lab CI | Test count, release journey and Python image |
| [Ansible Config Lab](https://github.com/m1stica1/ansible-config-lab/actions/workflows/acceptance.yml) | Ansible acceptance | Three play recaps and the reload count |
| [Helper for SysAdmins](https://github.com/m1stica1/Helper-for-SysAdmins/actions/workflows/checks.yml) | Checks | Matching test counts in all three Python jobs and the Chromium check |
| [Terraform Infrastructure Lab](https://github.com/m1stica1/terraform-infrastructure-lab/actions/workflows/lab.yml) | Terraform Infrastructure Lab | Contract, Checkov and Python checks and the `dev-drill` artifact |

## How updates work

1. A successful test workflow on the lab's own `main` branch triggers `Publish verified results`. Only `push` and `workflow_dispatch` runs qualify. The publisher selects the highest successful run number, then the latest attempt. It checks every expected job and parses the logs. The network and Terraform drills also require one matching artifact with a valid SHA-256 digest.
2. The publisher writes `.github/ci-results.json` and the content between `<!-- ci:results:start -->` and `<!-- ci:results:end -->` in the same commit. The snapshot contains the tested SHA, run and job IDs, UTC date, tool versions where available and validated metrics. Raw logs and archives stay out of Git.
3. The profile validates all six snapshots before updating the `summary` block and the six blocks named after the repositories. Run and job links are built from the repository names and numeric IDs. Keep diagrams, local results and other hand-written text outside the markers.

Kubernetes checks run on pushes to `main`, pull requests and manual dispatch. Pull request results stay on the PR. For new results, both `unit-and-manifest` and `kind-rollout` must succeed. The publisher checks the ordered evidence for the four sets of Service requests, the unhealthy Pod, rollback, continuous load and cleanup.

The [continuous test](https://github.com/m1stica1/kubernetes-rollout-lab#continuous-load) targets **2,000 requests/s**. Four Pods (`client`, `client-b`, `client-c` and `client-d`) each target 500 requests/s. Every request opens a new TCP connection. The trial starts before v1 exists and runs for up to 600 seconds. The published rate and availability cover requests from the first valid v1 response across the four clients through the final rollback check. Cold-start attempts and the 48 spot checks have separate counts.

The publisher requires at least 1,900 requests/s (95% of the target) and checks the measured rate against the request count and duration. The snapshot keeps the existing units. `target_rps` stores the combined target, `actual_rps_x100` stores the measured rate in hundredths of a request per second, and `load_ms` stores the duration in milliseconds. Historical snapshots at 20, 100, 500 and 1,000 requests/s remain readable.

The `kind-rollout` artifact contains the Pod streams in `client.jsonl`, `client-b.jsonl`, `client-c.jsonl` and `client-d.jsonl`, the combined timeline in `requests.jsonl`, the per-phase rates and response counts in `load.json`, and the rollout checks in `kind-results.txt`. The original local kind run remains separate.

The tables describe the latest successful test runs. A failed test leaves the previous result visible. An incomplete report, a broken marker or an unexpected job matrix stops publication. The existing snapshot can be reused after logs expire. A changed schema or parser may require a new test run.

Each lab grants its publisher `actions: read` and `contents: write` only in that repository. The profile uses public reads and its own `contents: write` permission. The built-in `GITHUB_TOKEN` pushes only changed files. These commits do not trigger another push workflow. There are no personal tokens or cross-repository writes.

## Run or troubleshoot

- In a lab, open **Actions → Publish verified results → Run workflow** on `main` to retry collection. If evidence expired before it could be saved, run the source tests again. For Kubernetes, use **Kubernetes rollout checks**.
- To refresh the profile immediately, run **Actions → Refresh profile results → Run workflow** on `main`. A cached public snapshot can take a few minutes to reflect a new commit.
- If a push loses a race with a manual edit, retry the publisher. It checks out the latest `main` and never force-pushes.
- Lab workflows pin this action to a full commit SHA. When changing a collector or lab renderer, first test and commit it here, then update the pin in the affected labs' `.github/workflows/publish-results.yml`. Keep the profile reader compatible with existing snapshots during the transition.

Run the offline tests from the profile repository root with Python 3.11 or later.

```sh
python3 -m unittest discover -s .github/actions/lab-results -v
```
