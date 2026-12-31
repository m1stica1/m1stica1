"""Parse the six lab contracts. Export only checked counters and version strings."""

import math
import re

NETWORK = "enterprise-network-lab"
KUBE = "kubernetes-rollout-lab"
RELEASE = "devops-release-lab"
ANSIBLE = "ansible-config-lab"
HELPER = "Helper-for-SysAdmins"
TERRAFORM = "terraform-infrastructure-lab"

MATRIX = ("Python 3.10 on ubuntu-latest", "Python 3.14 on ubuntu-latest",
          "Python 3.12 on windows-latest")
JOBS = {
    NETWORK: ("policy", "failover"),
    KUBE: ("unit-and-manifest", "kind-rollout"),
    RELEASE: ("test",),
    ANSIBLE: ("acceptance",),
    HELPER: (*MATRIX, "Demo in Chromium"),
    TERRAFORM: ("Contracts and static checks", "Live deployment and recovery"),
}

VERSION = r"[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,4}"
UBUNTU = r"[0-9]{2}\.[0-9]{2}"
IMAGE = rf"python:{VERSION}-slim"
KUBE_UNIT = dict(tests=int, python=VERSION, yaml=VERSION, ubuntu=UBUNTU)
KUBE_KIND = dict(**KUBE_UNIT, kind=VERSION, kubectl=VERSION, kubernetes=VERSION, samples=int)
KUBE_LOAD = dict(**KUBE_KIND, load_requests=int, load_ms=int, p95_ms=int, gap_ms=int, cold_requests=int)
KUBE_TARGET_RPS = 5000
KUBE_MAX_SECONDS = 600
SCHEMAS = {
    NETWORK: dict(tests=int, queries=int, alerts=int, sent=int, lost=int,
                  gap=float, ospf=float, bgp=float),
    KUBE: dict(**KUBE_LOAD, target_rps=int, actual_rps_x100=int),
    RELEASE: dict(tests=int, image=IMAGE, ubuntu=UBUNTU),
    ANSIBLE: dict(scenarios=int, reloads=int, ansible=VERSION, ubuntu=UBUNTU),
    HELPER: dict(tests=int, matrix=dict, browser_os=rf"Ubuntu {UBUNTU}"),
    TERRAFORM: dict(tests=int, contracts=int, checkov=int, terraform=VERSION,
                    docker=VERSION, requests=int, restored=int, preserved=int),
}


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def _matches(value, pattern):
    return isinstance(value, str) and re.fullmatch(pattern, value) is not None


def _validate_matrix(matrix):
    require(type(matrix) is dict and matrix.keys() == set(MATRIX), "Unexpected Python matrix")
    for name, row in matrix.items():
        require(type(row) is dict and row.keys() == {"python", "os"}, "Bad matrix row")
        require(_matches(row["python"], VERSION) and
                row["python"].startswith(name.split()[1] + "."), "Wrong Python version")
        os_format = rf"Ubuntu {UBUNTU}" if "ubuntu" in name else r"Windows Server [0-9]{4}"
        require(_matches(row["os"], os_format), "Wrong runner OS")


def validate(repo, metrics_dict):
    """Also check a saved snapshot before rendering it in the profile."""
    schema = SCHEMAS.get(repo) if isinstance(repo, str) else None
    data = metrics_dict
    # Snapshots from the original 20 rps trial lack measured rates.
    if repo == KUBE and type(data) is dict:
        for legacy in (KUBE_UNIT, KUBE_KIND, KUBE_LOAD):
            if data.keys() == legacy.keys():
                schema = legacy
    require(schema and type(data) is dict and data.keys() == schema.keys(), "Bad metric fields")
    for key, spec in schema.items():
        value = data[key]
        if spec is int:
            minimum = 0 if key in ("lost", "cold_requests") else 1
            valid = type(value) is int and minimum <= value < 10**9
        elif spec is float:
            valid = type(value) is float and math.isfinite(value) and 0 <= value < 86400
        elif spec is dict:
            _validate_matrix(value)
            continue
        else:
            valid = _matches(value, spec)
        require(valid, f"Bad metric: {key}")
    if repo == NETWORK:
        require(data["lost"] < data["sent"], "No ping replies")
    elif repo == KUBE and "load_requests" in data:
        require(data["gap_ms"] <= 250, "Continuous load gap exceeded 250 ms")
        require(data["load_ms"] <= data["gap_ms"] * data["load_requests"],
                "Request count cannot cover the measured interval")
        if "target_rps" in data:
            rate = data["actual_rps_x100"]
            # Saved runs keep their original bounds. New logs must match the current target.
            target = data["target_rps"]
            require(target in (100, 500, 1000, 2000, KUBE_TARGET_RPS)
                    and target * 95 <= rate <= target * 100.5,
                    "Unexpected load rate")
            if target >= 1000:
                require(data["load_ms"] <= KUBE_MAX_SECONDS * 1000 and
                        data["load_requests"] + data["cold_requests"] <= KUBE_MAX_SECONDS * target,
                        "Continuous load exceeds the trial window")
            # Duration rounds up to milliseconds, rate to the nearest hundredth.
            longest_us = data["load_ms"] * 1000
            shortest_us = longest_us - 999
            count_scaled = data["load_requests"] * 1_000_000 * 100
            require(count_scaled / longest_us - 0.5 <= rate <= count_scaled / shortest_us + 0.5,
                    "Measured rate does not match request count and duration")
    elif repo == ANSIBLE:
        require(data["scenarios"] == 3 and data["reloads"] == 1, "Unexpected acceptance result")
    elif repo == TERRAFORM:
        require(data["restored"] != data["preserved"], "Order IDs must differ")
    return data


def _clean(log):
    require(isinstance(log, str), "Invalid log")
    # GitHub prefixes even the blank lines in unittest output with a timestamp.
    log = re.sub(r"\x1b\[[0-9;]*m", "", log.lstrip("\ufeff"))
    lines = re.sub(r"(?m)^\d{4}-\d\d-\d\dT[\d:.]+Z ", "", log).splitlines()
    return "\n".join(line.strip() for line in lines if line.strip())


def _one(log, pattern):
    matches = re.findall("^" + pattern + "$", log, re.MULTILINE)
    require(len(matches) == 1, f"Missing or ambiguous evidence for {pattern}")
    return matches[0]


def _tests(log):
    # A skipped or expected-failure summary is not a clean pass.
    return int(_one(log, r"Ran ([0-9]+) tests? in [0-9.]+s\nOK"))


def _python(log):
    return _one(log, rf"Successfully set up CPython \(({VERSION})\)")


def _ubuntu(log):
    return _one(log, rf"Image: ubuntu-({UBUNTU})")


def _network(policy, drill, report):
    checks = re.findall(r"^PASS: ([0-9]+) dashboard queries and ([0-9]+) alert rules$", drill, re.M)
    require(len(checks) == 2 and checks[0] == checks[1], "Missing before/after monitoring checks")
    queries, alerts = map(int, checks[0])
    require(alerts == int(_one(policy, r"SUCCESS: ([0-9]+) rules found")), "Rule count mismatch")
    ospf, bgp = report["ospf"], report["bgp"]
    require(report["final_checks"] == "passed" and ospf["during"]["dev"] == "wg-east"
            and ospf["before"] == ospf["after"] and bgp["before"] == bgp["after"],
            "Unverified detour or recovery")
    for branch in ("pcwest", "pceast"):
        connection = bgp["connections"][branch]
        require(connection["node"] == "isp2" and connection["peer"] == "192.0.2.5",
                "Missing backup provider evidence")
    require(bgp["both_down"]["vip_routes"] == 0 and
            bgp["both_down"]["internal_http"] == "up at both branches", "Withdrawal failed")
    ping = ospf["ping"]
    require(type(ping["received"]) is int and ping["sent"] == ping["lost"] + ping["received"],
            "Inconsistent probe counts")
    return dict(tests=_tests(policy), queries=queries, alerts=alerts, sent=ping["sent"],
                lost=ping["lost"], gap=ping["max_reply_gap_s"], ospf=ospf["detour_verified_s"],
                bgp=bgp["backup_verified_s"])


def _load_metrics(line):
    match = re.fullmatch(
        rf"PASS: continuous load {KUBE_TARGET_RPS} rps, ([1-9][0-9]*)/\1 valid, 0 errors, "
        r"([0-9]+) ms, p95 ([0-9]+) ms, max gap ([0-9]+) ms, cold ([0-9]+)/([0-9]+), "
        r"actual ([1-9][0-9]{2,3})\.([0-9]{2}) rps", line
    )
    require(match, "Missing or invalid continuous load result")
    requests, duration, p95, gap, cold, total, whole, fraction = map(int, match.groups())
    require(requests + cold == total, "Inconsistent continuous request count")
    return dict(load_requests=requests, load_ms=duration, p95_ms=p95, gap_ms=gap, cold_requests=cold,
                target_rps=KUBE_TARGET_RPS, actual_rps_x100=whole * 100 + fraction)


def _kind(log):
    kind, client, server = _one(
        log, rf"Lab versions: kind ({VERSION}), kubectl ({VERSION}), Kubernetes ({VERSION})"
    )
    count = _one(log, r"PASS: ([1-9][0-9]*)/\1 Service requests served v1")
    load = _one(log, r"PASS: continuous load .*")
    sample = f"PASS: {count}/{count} Service requests served "
    # The same v2 response is required before, during and after the failed rollout.
    expected = [
        f"Lab versions: kind {kind}, kubectl {client}, Kubernetes {server}",
        sample + "v1",
        sample + "v2",
        "PASS: v3 rollout stalled; desired old replica availability preserved",
        "PASS: running v3 unready; v3 excluded from ready endpoints; ready v2 endpoints preserved",
        "PASS: direct v3 Pod /healthz returned HTTP 503 with unhealthy v3 payload",
        sample + "v2",
        "deployment.apps/demo rolled back",
        sample + "v2",
        load,
        "PASS: healthy image rollout, failed readiness gate, Service checks, explicit rollback",
        "PASS: kind cluster, temporary kubeconfig and lab image tags removed",
    ]
    evidence = [line for line in log.splitlines() if line in expected or
                re.fullmatch(r"PASS: [0-9]+/[0-9]+ Service requests served v[0-9]+", line)]
    require(evidence == expected, "Incomplete or inconsistent kind rollout evidence")
    return dict(kind=kind, kubectl=client, kubernetes=server, samples=int(count), **_load_metrics(load))


def _acceptance(log):
    _one(log, r"ansible-playbook --syntax-check deploy\.yml")
    recaps = re.findall(r"^localhost\s+: ok=\d+\s+changed=(\d+)\s+unreachable=0\s+failed=(\d+)\b",
                        log, re.MULTILINE)
    require(recaps == [("2", "0"), ("0", "0"), ("0", "1")], "Unexpected play recap")
    _one(log, r"PASS: deployed v2, unchanged rerun, invalid candidate rejected; "
              r"served v2, exactly one reload\.")
    version = _one(log, rf"Successfully installed (?:\S+ )*ansible-core-({VERSION})(?: \S+)*")
    return dict(scenarios=len(recaps), reloads=1, ansible=version, ubuntu=_ubuntu(log))


def _helper(logs):
    browser = logs["Demo in Chromium"]
    _one(browser, r"Demo browser checks passed\.")
    counts = {_tests(logs[name]) for name in MATRIX}
    require(len(counts) == 1, "Different test counts across Python versions")
    matrix = {}
    for name in MATRIX:
        log = logs[name]
        os = ("Ubuntu " + _ubuntu(log) if "ubuntu" in name else
              _one(log, r"Microsoft (Windows Server [0-9]{4})"))
        matrix[name] = dict(python=_python(log), os=os)
    return dict(tests=counts.pop(), matrix=matrix, browser_os="Ubuntu " + _ubuntu(browser))


def _terraform(checks, drill, report):
    _one(checks, r"All checks passed\.")
    _one(drill, r"Drill passed\. Report saved to \.run/drill\.json")
    contracts = int(_one(checks, r"Success! ([0-9]+) passed, 0 failed\."))
    policies = int(_one(checks, r"Checkov Terraform \{'passed': ([0-9]+), 'failed': 0, "
                                r"'skipped': 0, 'parsing_errors': 0[,}].*"))
    dockerfile = int(_one(checks, r"Passed checks: ([0-9]+), Failed checks: 0, Skipped checks: 0"))
    require(policies > 0 and dockerfile > 0, "Missing Checkov coverage")
    recovery, failover = report["recovery"], report["failover"]
    require(report["status"] == recovery["status"] == "passed" and
            report["ansible_changes"] == 0 and report["final_plan"] == {}, "Recovery failed")
    require(set(failover["during_outage"]) == {"app-1"}, "Unexpected outage responses")
    statuses = {event["status"] for event in failover["recovered"]["notifications"]
                if event["name"] == "ReplicaUnavailable" and event["component"] == "app-2"}
    require({"firing", "resolved"} <= statuses, "Missing alert transition")
    for stage, action in (("drift", "update"), ("recreate", "create"),
                          ("scale_out", "create"), ("scale_in", "delete")):
        require(list(report[stage].values()) == [action], f"Unexpected Terraform action: {stage}")
    return dict(tests=_tests(checks), contracts=contracts, checkov=policies + dockerfile,
                terraform=report["terraform"], docker=report["engine"],
                requests=failover["during_outage"]["app-1"], restored=recovery["restored_id"],
                preserved=recovery["preserved_id"])


def collect(repo, logs, report=None):
    """Read logs keyed by job name and, for network and Terraform, a decoded drill.json."""
    require(isinstance(repo, str) and repo in JOBS, "Unknown lab")
    require(type(logs) is dict and logs.keys() == set(JOBS[repo]), "Unexpected job set")
    clean = {name: _clean(log) for name, log in logs.items()}
    log = clean[JOBS[repo][0]]
    try:
        if repo == NETWORK:
            data = _network(log, clean["failover"], report)
        elif repo == KUBE:
            _one(log, r"##\[group\]Run bash -n scripts/rollout\.sh")
            version = _one(log, rf"Successfully installed (?:\S+ )*PyYAML-({VERSION})(?: \S+)*")
            data = dict(tests=_tests(log), python=_python(log), yaml=version, ubuntu=_ubuntu(log),
                        **_kind(clean["kind-rollout"]))
        elif repo == RELEASE:
            _one(log, r"test_complete_cli_release_journey \(.*\) \.\.\. ok")
            data = dict(tests=_tests(log), image=_one(log, rf"docker\.io/library/({IMAGE})"),
                        ubuntu=_ubuntu(log))
        elif repo == ANSIBLE:
            data = _acceptance(log)
        elif repo == HELPER:
            data = _helper(clean)
        else:
            data = _terraform(log, clean["Live deployment and recovery"], report)
    except (KeyError, TypeError, AttributeError) as exc:
        raise ValueError("Incomplete or malformed drill report") from exc
    return validate(repo, data)
