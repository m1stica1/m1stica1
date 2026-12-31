"""Small synthetic contracts. No live runner, network or archived logs required."""

import unittest

import metrics as m


def suite(n):
    return f"Ran {n} tests in 0.123s\n\nOK"


UBUNTU = "Image: ubuntu-26.04\n"
PYTHON = "Successfully set up CPython (3.12.7)\n"


class MetricTests(unittest.TestCase):
    def test_kubernetes_runner_log(self):
        log = (UBUNTU + PYTHON + "Successfully installed PyYAML-6.0.3\n"
               "##[group]Run bash -n scripts/rollout.sh\n" + suite(32))
        raw = "\ufeff" + "".join("2026-03-04T06:07:08.1234567Z " + line + "\r\n"
                                 for line in log.splitlines())
        self.assertEqual(m.collect(m.KUBE, {"unit-and-manifest": raw}),
                         dict(tests=32, python="3.12.7", yaml="6.0.3", ubuntu="26.04"))
        with self.assertRaises(ValueError):
            m.collect(m.KUBE, {"unit-and-manifest": raw.replace("bash -n", "bash")})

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
