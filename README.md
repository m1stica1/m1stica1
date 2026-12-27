![Nikita Chistyakov — DevOps, infrastructure and systems administration](https://raw.githubusercontent.com/m1stica1/m1stica1/main/assets/infrastructure.svg)

I'm **Nikita**, a systems administrator with **3+ years in IT**. I manage Linux systems, troubleshoot networks and automate routine operations. My work includes GitLab CI/CD and Kubernetes configuration.

[Connect on LinkedIn](https://www.linkedin.com/in/nikita-chistyakov-devops/) · Open to relocation for **DevOps, infrastructure and Linux systems roles**.

## Reliability labs

### [SLO Incident Replay](https://github.com/m1stica1/m1stica1/tree/main/slo-replay)

The replay checks **150,000 simulated requests** against a 99.9% availability target. The alert fires at minute 69 when both the 5-minute and 60-minute burn rates are above the threshold. It clears at minute 80 as the shorter window recovers.

[Timeline and demo](https://github.com/m1stica1/m1stica1/tree/main/slo-replay#slo-incident-replay) · [Alert logic](https://github.com/m1stica1/m1stica1/blob/1b60cdf263366827a9f94fbb397f75b20f7eb200/slo-replay/replay.py#L59-L90) · [11 tests](https://github.com/m1stica1/m1stica1/blob/main/slo-replay/tests/test_replay.py) · [Runbook](https://github.com/m1stica1/m1stica1/tree/main/slo-replay#operator-runbook)

### [SQLite Restore Drill](https://github.com/m1stica1/m1stica1/tree/main/restore-drill)

Can a backup pass an integrity check and still be wrong? A **one-cent discrepancy** slips past SQLite's check. The drill catches it by adding up the line items, restores the previous snapshot and reports one missing order.

[Recovery scenarios](https://github.com/m1stica1/m1stica1/tree/main/restore-drill#run-the-drill) · [Validation and fallback](https://github.com/m1stica1/m1stica1/blob/9509804f7deee8d9358df2d38fafb0547172bf14/restore-drill/drill.py#L47-L86) · [8 tests](https://github.com/m1stica1/m1stica1/blob/main/restore-drill/tests/test_drill.py) · [Runbook](https://github.com/m1stica1/m1stica1/tree/main/restore-drill#recovery-runbook)

<details>
<summary>Run both demos locally with Python 3.12</summary>

The demos use synthetic data and the Python standard library. SQLite 3.37+ is required for the restore drill.

```sh
git clone --depth 1 https://github.com/m1stica1/m1stica1.git
cd m1stica1
python slo-replay/replay.py
python restore-drill/drill.py --scenario mismatch
```

</details>

## Infrastructure projects

| Project | What to look for |
| --- | --- |
| [Kubernetes Rollout](https://github.com/m1stica1/kubernetes-rollout-lab) | The [rollout script](https://github.com/m1stica1/kubernetes-rollout-lab/blob/3c2e95b91dbcc6b288e190729a39ba1f73294833/scripts/rollout.sh#L46-L65) checks HTTP 503 on a candidate Pod, inspects EndpointSlices and tests Service routing before rollback. 28 local tests passed. The cluster drill is pending. |
| [Ansible Configuration](https://github.com/m1stica1/ansible-config-lab) | A config change, an identical rerun and an invalid revision cause [exactly one reload](https://github.com/m1stica1/ansible-config-lab/blob/afa4d08b1c1ff3d52ab90defcf7c033c6d8feff7/tools/acceptance.py#L48-L65) across three scenarios. |
| [Release & Rollback](https://github.com/m1stica1/devops-release-lab) | The [HTTP integration test](https://github.com/m1stica1/devops-release-lab/blob/f9a7da04702c3f192519a57f701c5dff36064430/tests/test_release.py#L44-L58) shows v2 still serving after v3 fails its health check, then an explicit rollback to v1. All 6 local tests passed. |
| [Helper for SysAdmins](https://github.com/m1stica1/Helper-for-SysAdmins) | A Python backend and browser UI for local network inventory. [Device updates](https://github.com/m1stica1/Helper-for-SysAdmins/blob/fe9e9430b992a1f037de0b5021ea0993c60b3eb6/app.py#L224-L263) preserve owner, location and notes across observations. |

The labs are AI-assisted learning projects. Test results refer to local runs.

## Tools I use

- **Systems and networking** · Ubuntu, Debian, Windows Server, Active Directory, SSH, DNS, VPN, VLANs, MikroTik
- **Delivery and automation** · Git, GitLab CI/CD, Docker, Docker Compose, Kubernetes, Ansible, Python, Bash, REST APIs, n8n
- **Operations** · Nginx, PostgreSQL, monitoring, alerting and incident troubleshooting

Currently exploring Terraform, Kubernetes operations, observability and DevSecOps.
