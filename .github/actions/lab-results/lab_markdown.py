"""Render the GitHub Actions section from one validated lab result."""


def _runtime(data):
    versions = " and ".join(
        f"`actions/{name}` v{version}" for name, version in sorted(data["actions"].items())
    )
    runtime = f"{versions} ran on **Node.js 24**" if data["node24"] else f"The workflow used {versions}"
    warning = ("a Node.js 20 deprecation warning" if data["node20_warning"]
               else "no Node.js 20 deprecation warnings")
    source = "The job logs" if len(data["jobs"]) > 1 else "The job log"
    return f"{runtime}. {source} contained {warning}."


def load_rates(m):
    if "target_rps" not in m:
        return "The continuous test targeted 20 requests per second."
    return (f"The continuous test targeted {m['target_rps']} requests per second and averaged "
            f"**{m['actual_rps_x100'] / 100:.2f} requests/s** after startup.")


def render(data: dict) -> str:
    """Return Markdown without a heading, boundary comments or a trailing newline."""
    repo = data["repo"]
    base = f"https://github.com/m1stica1/{repo}"
    run = f"{base}/actions/runs/{data['run']}"
    sha = data["sha"]
    attempt = f", attempt {data['attempt']}" if data["attempt"] > 1 else ""
    m = data["metrics"]

    def job(name, label):
        return f"[{label}]({run}/job/{data['jobs'][name]})"

    blocks = [
        f"[Run #{data['number']}{attempt}]({run}) **passed** on {data['date']} UTC at "
        f"commit [`{sha[:7]}`]({base}/commit/{sha}). [Workflow](.github/workflows/{data['workflow']})"
    ]
    if "actions" in data:
        blocks.append(_runtime(data))

    if repo == "enterprise-network-lab":
        blocks.append(
            "| Job | Observed result |\n"
            "| --- | --- |\n"
            f"| {job('policy', 'Policy and alert checks')} | **{m['tests']} Python tests** passed. "
            "Compose and Prometheus configuration checks passed. |\n"
            f"| {job('failover', 'Live failover drill')} | West rerouted through East. "
            f"**{m['lost']} of {m['sent']} probes** were lost. "
            f"The longest gap between replies was **{m['gap']:.3f} s**. |"
        )
        blocks.append(
            f"The drill confirmed the OSPF detour after **{m['ospf']:.3f} s** and the switch to ISP 2 "
            f"after **{m['bgp']:.3f} s** in separate fault scenarios. With both providers down, the "
            "external route disappeared and both branches still reached the HQ portal. The runner "
            f"verified {m['queries']} dashboard queries and {m['alerts']} alert rules before and "
            "after the drill. Final checks and cleanup passed."
        )
    elif repo == "kubernetes-rollout-lab":
        runner = job("unit-and-manifest", f"Ubuntu {m['ubuntu']} job")
        blocks.append(
            f"The {runner} passed `bash -n scripts/rollout.sh` and "
            f"**all {m['tests']} tests** with Python {m['python']} and PyYAML {m['yaml']}. "
            "The tests use loopback HTTP and Kubernetes API fixtures."
        )
        if "kind" in m:
            samples = m["samples"]
            total = 4 * samples
            blocks.append(
                f"The {job('kind-rollout', 'live rollout job')} ran Kubernetes {m['kubernetes']} "
                f"with kind {m['kind']} and kubectl {m['kubectl']}. "
                f"**{total}/{total} Service requests** returned the expected version "
                f"({samples} per phase, in order v1 → v2 → v2 → v2)."
            )
            if "load_requests" in m:
                intro = (f"{load_rates(m)} It counted" if "target_rps" in m else
                         "The continuous test targeted 20 requests per second and counted")
                blocks.append(
                    f"{intro} "
                    f"{m['cold_requests']} cold-start attempts separately. From the first valid "
                    f"v1 response through rollback, **{m['load_requests']} requests completed with "
                    f"0 errors** in {m['load_ms'] / 1000:.3f} s. The p95 latency was "
                    f"**{m['p95_ms']} ms**. The longest gap between request starts across the run "
                    f"was {m['gap_ms']} ms."
                )
            blocks.append(
                "The running v3 Pod returned **HTTP 503** on `/healthz` and stayed out of "
                "the ready endpoints. Both v2 replicas remained available. "
                "After `ProgressDeadlineExceeded`, the script explicitly rolled back to v2 "
                "and verified removal of the cluster, temporary kubeconfig and image tags."
            )
        else:
            blocks.append("The four rollout phases below ran separately in a local kind cluster.")
    elif repo == "devops-release-lab":
        blocks.append(
            f"The {job('test', 'release job')} passed **all {m['tests']} tests** in "
            f"`{m['image']}` on Ubuntu {m['ubuntu']}. The live service kept serving v2 "
            "after the candidate returned HTTP 503. Rollback then restored v1."
        )
    elif repo == "ansible-config-lab":
        runner = job("acceptance", f"Ubuntu {m['ubuntu']} job")
        reloads = f"{m['reloads']} reload" + ("" if m["reloads"] == 1 else "s")
        blocks.append(
            f"The {runner} used ansible-core {m['ansible']}. The syntax check and "
            f"**all {m['scenarios']} acceptance scenarios** passed with **{reloads}**. "
            "The expected validation failure in the last play left v2 in service."
        )
    elif repo == "Helper-for-SysAdmins":
        count = m["tests"]
        blocks.append(
            f"**All {count} tests passed in each of {len(m['matrix'])} environments**. "
            f"The separate {job('Demo in Chromium', 'Chromium job')} passed the JavaScript "
            f"syntax checks and the Playwright demo on {m['browser_os']}."
        )
        rows = ["| Runner | Python | Test result |", "| --- | --- | --- |"]
        for name, env in sorted(m["matrix"].items(), key=lambda item: (item[1]["os"], item[0])):
            result = job(name, f"{count}/{count} passed")
            rows.append(f"| {env['os']} | {env['python']} | {result} |")
        blocks.append("\n".join(rows))
    elif repo == "terraform-infrastructure-lab":
        blocks.append('<a name="continuous-integration"></a>')
        blocks.append(
            f"The {job('Contracts and static checks', 'validation job')} passed "
            f"{m['contracts']} Terraform contract tests, {m['checkov']} Checkov checks and "
            f"{m['tests']} Python tests, along with the format, lint and monitoring checks listed below."
        )
        blocks.append(
            f"The {job('Live deployment and recovery', 'live recovery job')} deployed dev with "
            f"Terraform {m['terraform']} and Docker Engine {m['docker']}. The `dev-drill` report recorded "
            f"**{m['requests']}/{m['requests']} successful requests** through `app-1` while `app-2` was down. "
            "The local webhook received both `firing` and `resolved` for `ReplicaUnavailable`."
        )
        blocks.append(
            "Terraform corrected drift, recreated the missing replica and scaled 2 → 3 → 2. "
            f"Database recovery restored order `{m['restored']}` and preserved order `{m['preserved']}`. "
            "The second Ansible pass made zero changes, the final Terraform plan was empty "
            "and cleanup checks passed."
        )
    else:
        raise ValueError(f"Unknown lab: {repo}")

    return "\n\n".join(blocks)
