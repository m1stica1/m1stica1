"""Data shared by a lab and the profile. No remote text is inserted verbatim."""
from datetime import date
import re

import metrics

OWNER = "m1stica1"
NETWORK, KUBE, RELEASE, ANSIBLE, HELPER, TERRAFORM = (
    "enterprise-network-lab", "kubernetes-rollout-lab", "devops-release-lab",
    "ansible-config-lab", "Helper-for-SysAdmins", "terraform-infrastructure-lab",
)
LABS = {
    NETWORK: ("Enterprise Network Lab", "lab.yml"),
    KUBE: ("Kubernetes Rollout Lab", "checks.yml"),
    RELEASE: ("DevOps Release Lab", "ci.yml"),
    ANSIBLE: ("Ansible Config Lab", "acceptance.yml"),
    HELPER: ("Helper for SysAdmins", "checks.yml"),
    TERRAFORM: ("Terraform Infrastructure Lab", "lab.yml"),
}
SNAPSHOT = ".github/ci-results.json"


def positive(value):
    return type(value) is int and 0 < value < 2**63


def validate(repo, data):
    if data["repo"] != repo or data["schema"] != 1 or data["workflow"] != LABS[repo][1]:
        raise ValueError(f"{repo}: inconsistent result source")
    if not re.fullmatch(r"[a-f0-9]{40}", data["sha"]):
        raise ValueError("Invalid commit")
    if date.fromisoformat(data["date"]).isoformat() != data["date"]:
        raise ValueError("Invalid date")
    jobs = data["jobs"]
    metrics.validate(repo, data["metrics"])
    expected = set(metrics.JOBS[repo])
    # Legacy snapshots predate the hosted cluster. New collections require both jobs.
    if repo == KUBE and "kind" not in data["metrics"]:
        expected = {"unit-and-manifest"}
    if set(jobs) != expected or len(set(jobs.values())) != len(jobs):
        raise ValueError(f"{repo}: incomplete job matrix")
    if not all(positive(n) for n in [data["run"], data["number"], data["attempt"], *jobs.values()]):
        raise ValueError("Invalid GitHub IDs")
    if repo in (KUBE, RELEASE, ANSIBLE):
        names = {"checkout", "setup-python"} if repo == KUBE else {"checkout"}
        if set(data["actions"]) != names or not all(
            re.fullmatch(r"\d+\.\d+\.\d+", version) for version in data["actions"].values()
        ):
            raise ValueError("Unexpected action versions")
        if any(type(data[k]) is not bool for k in ("node24", "node20_warning")):
            raise ValueError("Invalid Node runtime indicators")
    return data


def markers(name):
    return f"<!-- ci:{name}:start -->", f"<!-- ci:{name}:end -->"


def block(name, body):
    start, end = markers(name)
    return f"{start}\n\n{body.strip()}\n\n{end}"


def update(text, name, body):
    start, end = markers(name)
    if text.count(start) != 1 or text.count(end) != 1:
        raise ValueError(f"Expected one pair of markers for {name}")
    left, rest = text.split(start)
    old, right = rest.split(end)
    if "<!-- ci:" in old:
        raise ValueError(f"Nested markers in {name}")
    return left + block(name, body) + right
