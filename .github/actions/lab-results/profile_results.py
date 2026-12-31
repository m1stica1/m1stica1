"""Build the profile from the public, validated snapshots of the six pinned labs."""
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from collect_results import download
from lab_markdown import load_rates
from results import (
    ANSIBLE, HELPER, KUBE, LABS, NETWORK, OWNER, RELEASE, SNAPSHOT, TERRAFORM,
    update, validate,
)


def summary(repo, m):
    if repo == NETWORK:
        return (f"**{m['tests']} tests passed.** Both branches reached the service "
                f"via the backup ISP in **{m['bgp']:.3f} s**.")
    if repo == KUBE:
        if "target_rps" in m:
            return (f"**{m['tests']} tests passed.** The Service handled **{m['load_requests']} "
                    f"requests with 0 errors** at {m['actual_rps_x100'] / 100:.2f} requests/s "
                    "from the first valid v1 through rollback.")
        if "load_requests" in m:
            return (f"**{m['tests']} tests passed.** The Service handled **{m['load_requests']} "
                    "requests with 0 errors** from the first valid v1 response through rollback.")
        if "kind" in m:
            total = 4 * m["samples"]
            return (f"**{m['tests']} tests passed.** In kind, **{total}/{total} Service requests** "
                    "returned the expected version across four rollout phases.")
        return (f"The Bash syntax check and **{m['tests']} tests** for HTTP responses, "
                "manifests and rollout state passed.")
    if repo == RELEASE:
        return f"**{m['tests']} tests passed.** HTTP 503 blocked v3. Rollback restored v1."
    if repo == ANSIBLE:
        return (f"**{m['scenarios']} scenarios passed** with {m['reloads']} reload. "
                "Reapplying v2 changed nothing.")
    if repo == HELPER:
        return (f"**{m['tests']} tests passed** in each of {len(m['matrix'])} Python "
                "environments. Chromium verified filtered exports.")
    if repo == TERRAFORM:
        return (f"With one replica offline, the other returned "
                f"**HTTP 200 for {m['requests']}/{m['requests']} requests**.")
    raise ValueError("Unexpected project")


def details(repo, data, run):
    def job(name, label):
        return f"[{label}]({run}/job/{data['jobs'][name]})"

    m = data["metrics"]
    if repo == NETWORK:
        drill = job("failover", "GitHub Actions failover drill")
        return (
            f"| Simulated outage | Result from the {drill} |\n"
            "| --- | --- |\n"
            "| Direct link from West to HQ | OSPF rerouted traffic through East. "
            f"The test confirmed the new path and an HTTP response in **{m['ospf']:.3f} s**. "
            f"West lost {m['lost']} of {m['sent']} pings. The longest gap between replies "
            f"was **{m['gap']:.3f} s**. |\n"
            f"| Primary provider | In **{m['bgp']:.3f} s**, the test verified new HTTP connections "
            "from both branches through ISP 2 with the expected SNAT address `192.0.2.5`. |\n"
            "| Both providers | The external route disappeared. "
            "**Both branches still reached the HQ portal.** |\n\n"
            f"The {job('policy', 'policy job')} passed **{m['tests']} Python tests** and "
            f"validated {m['alerts']} alert rules. The live drill checked {m['queries']} "
            "dashboard queries before and after the outages."
        )
    if repo == KUBE:
        if "load_requests" in m:
            total = 4 * m["samples"]
            return (
                f"The {job('unit-and-manifest', 'test job')} passed the Bash syntax check and "
                f"**{m['tests']} tests**. The {job('kind-rollout', 'live kind job')} verified "
                f"**{total}/{total} Service requests** across four phases on Kubernetes "
                f"{m['kubernetes']}. When v3 returned **HTTP 503**, the Service kept routing to v2.\n\n"
                f"{load_rates(m)} It counted "
                f"{m['cold_requests']} cold-start attempts separately. From the first valid v1 "
                f"response through rollback, **{m['load_requests']} requests** completed in "
                f"{m['load_ms'] / 1000:.3f} s with **0 errors** and **{m['p95_ms']} ms p95 latency**. "
                f"The longest gap between request starts across the run was {m['gap_ms']} ms. "
                "The table below records a separate local run."
            )
        if "kind" in m:
            return (
                f"The {job('unit-and-manifest', 'test job')} passed the Bash syntax check and "
                f"**{m['tests']} tests**. The {job('kind-rollout', 'live kind job')} ran Kubernetes "
                f"{m['kubernetes']}. When v3 returned **HTTP 503**, all {m['samples']} Service "
                "requests in that phase still reached v2. The job verified rollback and cleanup. "
                "The table below records a separate local run."
            )
        return (
            f"The {job('unit-and-manifest', 'GitHub Actions job')} passed the Bash syntax check "
            f"and **{m['tests']} tests** with Python {m['python']}. It used loopback HTTP and "
            "simulated Kubernetes API responses. The table below shows a separate run in kind."
        )
    if repo == RELEASE:
        return (
            f"The {job('test', 'GitHub Actions release job')} passed **all {m['tests']} tests**. "
            "The integration test kept one HTTP service running through promotion, rejection and rollback."
        )
    if repo == ANSIBLE:
        return (
            f"The {job('acceptance', 'GitHub Actions acceptance job')} passed the syntax check "
            f"and **all {m['scenarios']} scenarios** with ansible-core {m['ansible']}. "
            f"The suite recorded **{m['reloads']} reload**."
        )
    if repo == HELPER:
        links = [job(name, f"{row['os']} with Python {row['python']}")
                 for name, row in sorted(m["matrix"].items())]
        return (
            f"All **{m['tests']} Python tests** passed on {', '.join(links[:-1])} and {links[-1]}. "
            f"A separate {job('Demo in Chromium', 'Chromium test')} confirmed that edits survived "
            "a page reload and both exports contained only the matching device."
        )
    if repo == TERRAFORM:
        return (
            f"The {job('Contracts and static checks', 'GitHub Actions validation job')} passed "
            f"**{m['contracts']} Terraform tests**, **{m['checkov']} Checkov checks** and "
            f"**{m['tests']} Python tests**. The {job('Live deployment and recovery', 'recovery job')} "
            "deployed `dev`, ran the following checks and verified cleanup.\n\n"
            "| Test | Observed result |\n"
            "| --- | --- |\n"
            f"| Stop one replica | The remaining replica served **{m['requests']} of "
            f"{m['requests']} requests with HTTP 200**. Alertmanager reported the outage and recovery. |\n"
            "| Change a restart policy and delete a replica | Terraform corrected the policy "
            "in place and recreated only the missing replica. |\n"
            "| Scale 2 → 3 → 2 replicas | Terraform added and removed only the third replica. "
            "Nginx and PostgreSQL kept their container IDs. |\n"
            f"| Restore a PostgreSQL order | The recovery script restored order `{m['restored']}` "
            f"from backup and preserved order `{m['preserved']}`, which arrived after the backup. |\n"
            "| Check idempotence | The final Terraform plan showed **no changes**. "
            "A second Ansible run reported `changed=0`. |"
        )
    raise ValueError("Unexpected project")


def render(text, snapshots):
    if snapshots.keys() != LABS.keys():
        raise ValueError("Expected snapshots for all six labs")
    rows = ["| Project | Verified result | GitHub Actions |", "| --- | --- | --- |"]
    count = 0
    for repo, (title, _) in LABS.items():
        data = validate(repo, snapshots[repo])
        count += len(data["jobs"])
        base = f"https://github.com/{OWNER}/{repo}"
        run = f"{base}/actions/runs/{data['run']}"
        attempt = f", attempt {data['attempt']}" if data["attempt"] > 1 else ""
        rows.append(
            f"| [{title}]({base}) | {summary(repo, data['metrics'])} | "
            f"[Run #{data['number']}{attempt}]({run})<br>{data['date']} |"
        )
        text = update(text, repo, details(repo, data, run))
    intro = (
        f"**{count} of {count} jobs passed** across six projects. "
        "The table shows the latest successful test runs on `main` (UTC). "
        f"[Updated hourly](https://github.com/{OWNER}/{OWNER}/actions/workflows/profile-results.yml)."
    )
    return update(text, "summary", intro + "\n\n" + "\n".join(rows))


def main():
    if os.environ["GITHUB_REPOSITORY"] != f"{OWNER}/{OWNER}":
        raise ValueError("Unexpected repository")
    snapshots = {}
    for repo in LABS:
        url = f"https://raw.githubusercontent.com/{OWNER}/{repo}/main/{SNAPSHOT}"
        snapshots[repo] = validate(repo, json.loads(download(url, limit=32_768)))
        print(f"{repo} run #{snapshots[repo]['number']} at {snapshots[repo]['sha']}")
    path = Path("README.md")
    body = render(path.read_bytes().decode(), snapshots)
    path.write_bytes(body.encode())


if __name__ == "__main__":
    main()
