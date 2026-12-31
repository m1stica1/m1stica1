"""Small synthetic contracts. No live runner, network or archived logs required."""

import unittest

import metrics as m


def suite(n):
    return f"Ran {n} tests in 0.123s\n\nOK"


UBUNTU = "Image: ubuntu-26.04\n"
PYTHON = "Successfully set up CPython (3.12.7)\n"
UNIT = (UBUNTU + PYTHON + "Successfully installed PyYAML-6.0.3\n"
        "##[group]Run bash -n scripts/rollout.sh\n" + suite(32))
KIND = """Lab versions: kind 0.33.0, kubectl 1.37.1, Kubernetes 1.37.0
PASS: 12/12 Service requests served v1
PASS: 12/12 Service requests served v2
PASS: v3 rollout stalled; desired old replica availability preserved
PASS: running v3 unready; v3 excluded from ready endpoints; ready v2 endpoints preserved
PASS: direct v3 Pod /healthz returned HTTP 503 with unhealthy v3 payload
PASS: 12/12 Service requests served v2
deployment.apps/demo rolled back
PASS: 12/12 Service requests served v2
PASS: continuous load 5000 rps, 404999/404999 valid, 0 errors, 81000 ms, p95 7 ms, max gap 70 ms, cold 15000/419999, actual 4999.99 rps
PASS: healthy image rollout, failed readiness gate, Service checks, explicit rollback
PASS: kind cluster, temporary kubeconfig and lab image tags removed"""


def timestamped(log):
    return "\ufeff" + "".join("2026-03-04T06:07:08.1234567Z " + line + "\r\n"
                               for line in log.splitlines())


class MetricTests(unittest.TestCase):
    def test_kubernetes_runner_log(self):
        raw = KIND.replace("PASS: v3", 'error: deployment "demo" exceeded its progress deadline\nPASS: v3')
        jobs = {"unit-and-manifest": timestamped(UNIT), "kind-rollout": timestamped(raw)}
        old = dict(tests=32, python="3.12.7", yaml="6.0.3", ubuntu="26.04")
        self.assertEqual(m.validate(m.KUBE, old), old)
        live = dict(**old, kind="0.33.0", kubectl="1.37.1", kubernetes="1.37.0", samples=12)
        self.assertEqual(m.validate(m.KUBE, live), live)
        old_load = dict(**live, load_requests=1620, load_ms=81000, p95_ms=7, gap_ms=70, cold_requests=30)
        self.assertEqual(m.validate(m.KUBE, old_load), old_load)
        self.assertEqual(m.collect(m.KUBE, jobs),
                         dict(**live, load_requests=404999, load_ms=81000, p95_ms=7, gap_ms=70,
                              cold_requests=15000, target_rps=5000, actual_rps_x100=499999))
        with self.assertRaises(ValueError):
            m.validate(m.KUBE, dict(**old, samples=12))
        with self.assertRaises(ValueError):
            m.collect(m.KUBE, {"unit-and-manifest": UNIT})
        with self.assertRaises(ValueError):
            m.collect(m.KUBE, {**jobs, "unit-and-manifest": UNIT.replace("bash -n", "bash")})
        with self.assertRaises(ValueError):
            m.collect(m.KUBE, {"unit-and-manifest": UNIT + "\n" + KIND, "kind-rollout": ""})

    def test_kind_requires_each_phase_in_order_through_cleanup(self):
        lines = KIND.splitlines()
        for i in range(len(lines)):
            missing = lines[:i] + lines[i + 1:]
            duplicate = lines[:i] + [lines[i]] + lines[i:]
            swapped = lines.copy()
            swapped[i - 1], swapped[i] = swapped[i], swapped[i - 1]
            for other in (missing, duplicate, swapped):
                with self.subTest(line=i), self.assertRaises(ValueError):
                    m.collect(m.KUBE, {"unit-and-manifest": UNIT, "kind-rollout": "\n".join(other)})

    def test_kind_requires_consistent_service_samples(self):
        jobs = {"unit-and-manifest": UNIT, "kind-rollout": KIND.replace("12/12", "8/8")}
        self.assertEqual(m.collect(m.KUBE, jobs)["samples"], 8)
        for bad in (KIND.replace("12/12", "0/0"), KIND.replace("12/12", "11/12", 1),
                    KIND.replace("served v2", "served v3", 1), KIND.replace("12/12", "24/24", 1),
                    KIND.replace("503", "200"), KIND.replace("0.33.0", "latest")):
            with self.subTest(log=bad), self.assertRaises(ValueError):
                m.collect(m.KUBE, {**jobs, "kind-rollout": bad})

    def test_kind_load_counts_cold_start_separately_and_rejects_bad_evidence(self):
        jobs = {"unit-and-manifest": UNIT, "kind-rollout": KIND.replace("15000/419999", "0/404999")}
        metrics = m.collect(m.KUBE, jobs)
        self.assertEqual(metrics["cold_requests"], 0)
        for before, after in (("5000 rps", "20 rps"), ("404999/404999", "404998/404999"),
                              ("0 errors", "1 errors"), ("15000/419999", "15000/420000"),
                              (", actual 4999.99 rps", ""), ("4999.99", "4999.9"), ("4999.99", "4999.00"),
                              ("p95 7", "p95 0"), ("gap 70", "gap 251"),
                              ("81000 ms", "0 ms"), ("gap 70", "gap 0")):
            with self.subTest(change=after), self.assertRaises(ValueError):
                m.collect(m.KUBE, {**jobs, "kind-rollout": KIND.replace(before, after)})
        for bad in ({"load_requests": True}, {"cold_requests": -1}, {"gap_ms": 251},
                    {"target_rps": 20}, {"target_rps": 5000.0}, {"actual_rps_x100": "499999"},
                    {"load_ms": 0}, {"p95_ms": "7"}):
            with self.subTest(change=bad), self.assertRaises(ValueError):
                m.validate(m.KUBE, {**metrics, **bad})
        del metrics["p95_ms"]
        with self.assertRaises(ValueError):
            m.validate(m.KUBE, metrics)

    def test_previous_target_allowed_only_in_saved_snapshots(self):
        data = m.collect(m.KUBE, {"unit-and-manifest": UNIT, "kind-rollout": KIND})
        for target, rate, count, cold in (
                (100, 9999, 8099, 150), (500, 49999, 40499, 1500),
                (1000, 99999, 80999, 3000), (2000, 199999, 161999, 6000)):
            old_log = (KIND.replace("5000 rps", f"{target} rps")
                       .replace("404999/404999", f"{count}/{count}")
                       .replace("15000/419999", f"{cold}/{count + cold}")
                       .replace("4999.99", f"{rate / 100:.2f}"))
            with self.assertRaises(ValueError):
                m.collect(m.KUBE, {"unit-and-manifest": UNIT, "kind-rollout": old_log})
            old = dict(data, target_rps=target, actual_rps_x100=rate, load_requests=count, cold_requests=cold)
            self.assertEqual(m.validate(m.KUBE, old), old)
            if count < old["load_ms"]:
                with self.assertRaisesRegex(ValueError, "cannot cover"):
                    m.validate(m.KUBE, dict(old, gap_ms=1))

    def test_kind_four_digit_rate_and_full_trial_window(self):
        log = (KIND.replace("404999/404999", "3000000/3000000").replace("81000 ms", "600000 ms")
               .replace("15000/419999", "0/3000000").replace("4999.99", "5000.00"))
        row = m.collect(m.KUBE, {"unit-and-manifest": UNIT, "kind-rollout": log})
        self.assertEqual(row["actual_rps_x100"], 500000)
        for target in (1000, 2000, 5000):
            sample = dict(row, load_requests=600 * target, target_rps=target, actual_rps_x100=100 * target)
            self.assertEqual(m.validate(m.KUBE, sample), sample)
            for change in (dict(load_ms=600001), dict(cold_requests=1)):
                with self.assertRaisesRegex(ValueError, "trial window"):
                    m.validate(m.KUBE, sample | change)

    def test_kind_publisher_checks_combined_rate(self):
        for count, rate in ((384750, "4750.00"), (384749, "4749.99")):
            log = (KIND.replace("404999/404999", f"{count}/{count}")
                   .replace("15000/419999", f"15000/{15000 + count}").replace("4999.99", rate))
            jobs = {"unit-and-manifest": UNIT, "kind-rollout": log}
            if count == 384750:
                self.assertEqual(m.collect(m.KUBE, jobs)["actual_rps_x100"], 475000)
            else:
                with self.assertRaisesRegex(ValueError, "Unexpected load rate"):
                    m.collect(m.KUBE, jobs)

    def test_kind_rejects_multiple_client_summaries_instead_of_one_aggregate(self):
        combined = next(line for line in KIND.splitlines() if line.startswith("PASS: continuous load"))
        client = ("PASS: continuous load 500 rps, 40500/40500 valid, 0 errors, 81000 ms, "
                  "p95 7 ms, max gap 70 ms, cold 1500/42000, actual 500.00 rps")
        for summaries in ([client] * 10, [combined, client]):
            log = KIND.replace(combined, "\n".join(summaries))
            with self.assertRaisesRegex(ValueError, "ambiguous evidence"):
                m.collect(m.KUBE, {"unit-and-manifest": UNIT, "kind-rollout": log})

    def test_kind_rate_respects_thresholds_and_duration_rounding(self):
        data = m.collect(m.KUBE, {"unit-and-manifest": UNIT, "kind-rollout": KIND})
        for target, low, high in (
                (100, 9500, 10050), (500, 47500, 50250), (1000, 95000, 100500),
                (2000, 190000, 201000), (5000, 475000, 502500)):
            for rate in (low, target * 100, high, low - 1, high + 1):
                row = dict(data, target_rps=target, load_ms=100000, load_requests=rate, actual_rps_x100=rate)
                if low <= rate <= high:
                    self.assertEqual(m.validate(m.KUBE, row), row)
                else:
                    with self.assertRaises(ValueError):
                        m.validate(m.KUBE, row)
        # 7999 in 79993.9 ms rounds to 100.00 rps, but using 79994 ms directly gives 99.99.
        rounded = dict(data, target_rps=100, load_ms=79994, load_requests=7999, actual_rps_x100=10000)
        self.assertEqual(m.validate(m.KUBE, rounded), rounded)
        # 39999 requests over 79998.1 ms round to 500.00 rps before rounding up the duration.
        rounded = dict(data, target_rps=500, load_ms=79999, load_requests=39999, actual_rps_x100=50000)
        self.assertEqual(m.validate(m.KUBE, rounded), rounded)
        rounded = dict(data, target_rps=1000, load_ms=80001, load_requests=80000, actual_rps_x100=100000)
        self.assertEqual(m.validate(m.KUBE, rounded), rounded)
        rounded = dict(data, target_rps=2000, load_ms=80001, load_requests=160000, actual_rps_x100=200000)
        self.assertEqual(m.validate(m.KUBE, rounded), rounded)
        rounded = dict(data, load_ms=80001, load_requests=400000, actual_rps_x100=500000)
        self.assertEqual(m.validate(m.KUBE, rounded), rounded)
        for field in ("target_rps", "actual_rps_x100"):
            with self.assertRaises(ValueError):
                m.validate(m.KUBE, {k: v for k, v in data.items() if k != field})

    def test_release_requires_one_clean_summary(self):
        log = (UBUNTU + "docker.io/library/python:3.13.4-slim\n"
               "test_complete_cli_release_journey (case) ... ok\n" + suite(8))
        data = m.collect(m.RELEASE, {"test": log})
        self.assertEqual(data, dict(tests=8, image="python:3.13.4-slim", ubuntu="26.04"))
        for bad in (log + " (skipped=1)", log + "\n" + suite(9), log.replace("OK", "FAILED"),
                    log.replace("8 tests", "0 tests"), log.replace("journey", "missing")):
            with self.subTest(log=bad), self.assertRaises(ValueError):
                m.collect(m.RELEASE, {"test": bad})

    def test_ansible_expected_failure_is_part_of_the_scenario(self):
        log = UBUNTU + (
            "\x1b[36;1mansible-playbook --syntax-check deploy.yml\x1b[0m\n"
            "Successfully installed PyYAML-6.0.5 ansible-core-2.21.1 cffi-2.1.1\n"
            "localhost  : ok=4 changed=2 unreachable=0 failed=0 skipped=0\n"
            "localhost  : ok=3 changed=0 unreachable=0 failed=0 skipped=0\n"
            "localhost  : ok=1 changed=0 unreachable=0 failed=1 skipped=0\n"
            "PASS: deployed v2, unchanged rerun, invalid candidate rejected; "
            "served v2, exactly one reload.")
        self.assertEqual(m.collect(m.ANSIBLE, {"acceptance": log}),
                         dict(ubuntu="26.04", ansible="2.21.1", scenarios=3, reloads=1))
        for bad in (log.replace("failed=1", "failed=0"), log.replace("changed=0", "changed=1"),
                    log.replace("one reload", "two reloads")):
            with self.assertRaises(ValueError):
                m.collect(m.ANSIBLE, {"acceptance": bad})

    def test_matrix_checks_every_environment_and_the_browser(self):
        jobs = {"Demo in Chromium": UBUNTU + "Demo browser checks passed."}
        for name in m.MATRIX:
            os = UBUNTU if "ubuntu" in name else "Microsoft Windows Server 2025\n"
            jobs[name] = os + PYTHON.replace("3.12", name.split()[1]) + suite(48)
        data = m.collect(m.HELPER, jobs)
        self.assertEqual(data["tests"], 48)
        self.assertEqual(data["matrix"][m.MATRIX[2]]["os"], "Windows Server 2025")
        for bad in ("", "Demo browser checks failed."):
            with self.assertRaises(ValueError):
                m.collect(m.HELPER, {**jobs, "Demo in Chromium": bad})
        first = m.MATRIX[0]
        with self.assertRaises(ValueError):
            m.collect(m.HELPER, {**jobs, first: jobs[first].replace("48 tests", "49 tests")})
        data["matrix"][first]["os"] = "Ubuntu 26.04\n| new row |"
        with self.assertRaises(ValueError):
            m.validate(m.HELPER, data)

    def test_network_checks_both_measurements_and_probe_counts(self):
        check = "PASS: 8 dashboard queries and 5 alert rules\n"
        jobs = {"policy": suite(21) + "\nSUCCESS: 5 rules found", "failover": check * 2}
        report = {
            "final_checks": "passed",
            "ospf": {"before": {"dev": "wg-hq"}, "after": {"dev": "wg-hq"},
                     "during": {"dev": "wg-east"}, "detour_verified_s": 2.45,
                     "ping": {"sent": 30, "received": 27, "lost": 3, "max_reply_gap_s": 2.1}},
            "bgp": {"before": {"dev": "eth1"}, "after": {"dev": "eth1"},
                    "backup_verified_s": 0.35,
                    "connections": {pc: {"node": "isp2", "peer": "192.0.2.5"}
                                    for pc in ("pcwest", "pceast")},
                    "both_down": {"vip_routes": 0, "internal_http": "up at both branches"}},
        }
        result = m.collect(m.NETWORK, jobs, report)
        self.assertEqual(result, dict(queries=8, alerts=5, tests=21, sent=30, lost=3,
                                      gap=2.1, ospf=2.45, bgp=0.35))
        for bad in (float("nan"), float("inf"), -0.5, True):
            with self.assertRaises(ValueError):
                m.validate(m.NETWORK, {**result, "gap": bad})
        with self.assertRaises(ValueError):
            m.collect(m.NETWORK, {**jobs, "failover": check}, report)
        report["ospf"]["ping"]["received"] = 26
        with self.assertRaises(ValueError):
            m.collect(m.NETWORK, jobs, report)

    def test_terraform_distinguishes_checks_and_live_evidence(self):
        checks = ("Success! 11 passed, 0 failed.\n"
                  "Checkov Terraform {'passed': 6, 'failed': 0, 'skipped': 0, 'parsing_errors': 0}\n"
                  "Passed checks: 20, Failed checks: 0, Skipped checks: 0\n"
                  + suite(7) + "\nAll checks passed.")
        logs = {"Contracts and static checks": checks,
                "Live deployment and recovery": "Drill passed. Report saved to .run/drill.json"}
        events = [dict(name="ReplicaUnavailable", component="app-2", status=status)
                  for status in ("firing", "resolved")]
        report = dict(status="passed", engine="27.0.1", terraform="1.11.3", ansible_changes=0,
                      final_plan={}, recovery=dict(status="passed", restored_id=3, preserved_id=9),
                      drift={"one": "update"}, recreate={"two": "create"},
                      scale_in={"three": "delete"}, scale_out={"three": "create"},
                      failover=dict(during_outage={"app-1": 24}, recovered=dict(notifications=events)))
        self.assertEqual(m.collect(m.TERRAFORM, logs, report),
                         dict(tests=7, contracts=11, checkov=26, terraform="1.11.3", docker="27.0.1",
                              requests=24, restored=3, preserved=9))
        for bad in (None, {}, {**report, "status": "failed"}, {**report, "final_plan": {"x": 1}}):
            with self.assertRaises(ValueError):
                m.collect(m.TERRAFORM, logs, bad)
        events.pop()
        with self.assertRaises(ValueError):
            m.collect(m.TERRAFORM, logs, report)

    def test_unknown_jobs_and_invalid_saved_metrics_are_rejected(self):
        for repo, logs in (("unknown", {}), (m.KUBE, {}), (m.RELEASE, {"test": "", "other": ""})):
            with self.assertRaises(ValueError):
                m.collect(repo, logs)
        valid = dict(tests=5, image="python:3.12.16-slim", ubuntu="26.04")
        for update in ({"tests": True}, {"tests": -1}, {"tests": 1.5}, {"tests": "100"},
                       {"image": "python:3.12.16-slim\n[link](url)"}, {"ubuntu": "bad"},
                       {"unexpected": True}):
            with self.assertRaises(ValueError):
                m.validate(m.RELEASE, {**valid, **update})


if __name__ == "__main__":
    unittest.main()
