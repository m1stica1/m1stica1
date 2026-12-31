"""A change in one lab must update both of its links and no unrelated prose."""
from copy import deepcopy
import unittest

import metrics
from profile_results import render
from results import ANSIBLE, HELPER, KUBE, LABS, NETWORK, RELEASE, TERRAFORM, block


def samples():
    matrix = {
        name: {"os": "Ubuntu 24.04" if "ubuntu" in name else "Windows Server 2025",
               "python": name.split()[1] + ".2"} for name in metrics.MATRIX
    }
    values = {
        NETWORK: dict(tests=15, queries=5, alerts=4, sent=30, lost=2, gap=1.2, ospf=1.3, bgp=0.4),
        KUBE: dict(tests=26, python="3.12.3", yaml="6.0.3", ubuntu="24.04",
                   kind="0.33.0", kubectl="1.37.0", kubernetes="1.37.0", samples=12),
        RELEASE: dict(tests=6, image="python:3.13.4-slim", ubuntu="24.04"),
        ANSIBLE: dict(scenarios=3, reloads=1, ansible="2.20.4", ubuntu="24.04"),
        HELPER: dict(tests=34, matrix=matrix, browser_os="Ubuntu 24.04"),
        TERRAFORM: dict(tests=4, contracts=8, checkov=31, terraform="1.12.2",
                        docker="28.0.4", requests=15, restored=3, preserved=400),
    }
    snapshots = {}
    for i, (repo, (_, workflow)) in enumerate(LABS.items(), 1):
        ids = {job: i * 100 + j for j, job in enumerate(metrics.JOBS[repo])}
        data = dict(schema=1, repo=repo, workflow=workflow, run=i, number=i, attempt=1,
                    sha="a" * 40, date="2026-03-20", jobs=ids, metrics=values[repo])
        if repo in (KUBE, RELEASE, ANSIBLE):
            data.update(actions={"checkout": "7.0.1"}, node24=True, node20_warning=False)
            if repo == KUBE:
                data["actions"]["setup-python"] = "7.1.0"
        snapshots[repo] = data
    return snapshots


class ProfileTests(unittest.TestCase):
    def setUp(self):
        self.text = "\n\n![diagram](diagram.svg)\n\n".join(
            block(name, "old") for name in ("summary", *LABS)
        )
        self.data = samples()

    def test_links_are_complete_and_repeatable(self):
        text = render(self.text, self.data)
        self.assertIn("12 of 12 jobs passed", text)
        self.assertIn("48/48 Service requests", text)
        self.assertEqual(text.count("![diagram](diagram.svg)"), 6)
        for repo, data in self.data.items():
            run = f"/{repo}/actions/runs/{data['run']}"
            self.assertEqual(text.count(run + ")"), 1)
            for job in data["jobs"].values():
                self.assertEqual(text.count(f"{run}/job/{job})"), 1)
        self.assertEqual(text, render(text, self.data))

    def test_existing_kind_snapshot_stays_valid_until_first_live_run(self):
        data = self.data[KUBE]
        for field in ("kind", "kubectl", "kubernetes", "samples"):
            del data["metrics"][field]
        with self.assertRaises(ValueError):
            render(self.text, self.data)
        del data["jobs"]["kind-rollout"]
        text = render(self.text, self.data)
        self.assertIn("11 of 11 jobs passed", text)
        self.assertNotIn("live kind job", text)

    def test_continuous_load_is_separate_from_checkpoint_samples(self):
        legacy = render(self.text, self.data)
        self.assertNotIn("continuous test", legacy)
        self.data[KUBE]["metrics"].update(load_requests=1620, load_ms=81000, p95_ms=7,
                                           gap_ms=70, cold_requests=30)
        text = render(legacy, self.data)
        self.assertIn("targeted 20 requests per second. It counted", text)
        for detail in ("48/48 Service requests", "1620 requests", "30 cold-start attempts",
                       "first valid v1 response", "7 ms p95", "70 ms", "0 errors", "81.000 s"):
            self.assertIn(detail, text)
        self.assertEqual(text.count("/kubernetes-rollout-lab/actions/runs/2/job/"), 2)
        self.assertEqual(render(text, self.data), text)
        previous = 20
        for target, actual, count, cold in (
                (100, 9999, 8099, 30), (500, 49999, 40499, 1500),
                (1000, 100000, 81000, 3000), (2000, 199999, 161999, 6000),
                (5000, 499999, 404999, 15000)):
            with self.subTest(target=target):
                self.data[KUBE]["metrics"].update(load_requests=count, cold_requests=cold,
                                                   target_rps=target, actual_rps_x100=actual)
                text = render(text, self.data)
                self.assertEqual(text.count(f"{actual / 100:.2f} requests/s"), 2)
                self.assertEqual(text.count(f"{count} requests"), 2)
                self.assertIn(f"targeted {target} requests per second", text)
                self.assertNotIn(f"targeted {previous} requests per second", text)
                self.assertIn(f"{cold} cold-start attempts", text)
                self.assertEqual(render(text, self.data), text)
                previous = target

    def test_new_data_replaces_both_old_links_and_counts(self):
        initial = render(self.text, self.data)
        changed = deepcopy(self.data)
        changed[RELEASE].update(run=71, number=40, jobs={"test": 999})
        changed[RELEASE]["metrics"]["tests"] = 57
        updated = render(initial, changed)
        self.assertEqual(updated.count("57 tests"), 2)
        self.assertEqual(updated.count("/actions/runs/71"), 2)
        self.assertNotIn("/actions/runs/3/", updated)
        self.assertIn("/actions/runs/71/job/999)", updated)
        self.assertEqual(updated, render(self.text, changed))

    def test_reject_incomplete_or_corrupt_data(self):
        with self.assertRaises(ValueError):
            render(self.text, {RELEASE: self.data[RELEASE]})
        self.data[HELPER]["metrics"]["tests"] = -1
        with self.assertRaises(ValueError):
            render(self.text, self.data)


if __name__ == "__main__":
    unittest.main()
