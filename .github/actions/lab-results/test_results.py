"""Offline checks for selecting a run, reading evidence and limiting the edit."""
import hashlib
import io
import os
import unittest
from unittest.mock import patch
import zipfile

import collect_results as ci
import lab_markdown
from results import KUBE, OWNER, RELEASE, block, update, validate


def run_info(**changes):
    return dict(
        id=120, run_number=12, run_attempt=1, head_branch="main", event="push",
        head_repository={"full_name": f"{OWNER}/{RELEASE}"}, path=".github/workflows/ci.yml",
        head_sha="a" * 40, status="completed", conclusion="success",
        updated_at="2026-03-20T14:00:00Z",
    ) | changes


def sample():
    return dict(
        schema=1, repo=RELEASE, workflow="ci.yml", run=120, number=12, attempt=1,
        sha="a" * 40, date="2026-03-20", jobs={"test": 1234},
        metrics=dict(tests=8, image="python:3.13.4-slim", ubuntu="26.04"),
        actions={"checkout": "7.0.1"}, node24=True, node20_warning=False,
    )


class ResultTests(unittest.TestCase):
    def test_kubernetes_publishes_main_checks_only_and_keeps_kind_separate(self):
        run = run_info(head_repository={"full_name": f"{OWNER}/{KUBE}"},
                       path=".github/workflows/checks.yml")
        for event in ("push", "workflow_dispatch"):
            self.assertTrue(ci.eligible(KUBE, run | {"event": event}))
        self.assertFalse(ci.eligible(KUBE, run | {"event": "pull_request"}))
        self.assertFalse(ci.eligible(KUBE, run | {"head_branch": "feature"}))
        data = sample() | dict(
            repo=KUBE, workflow="checks.yml", jobs={"unit-and-manifest": 1234},
            actions={"checkout": "7.0.1", "setup-python": "7.1.0"},
            metrics=dict(tests=28, python="3.12.16", yaml="6.0.3", ubuntu="26.04"),
        )
        body = lab_markdown.render(validate(KUBE, data))
        self.assertNotIn("manually triggered", body)
        self.assertIn("all 28 tests", body)
        self.assertIn("separately in a local kind cluster", body)
        data["metrics"].update(kind="0.33.0", kubectl="1.37.0", kubernetes="1.37.0", samples=12)
        with self.assertRaises(ValueError):
            validate(KUBE, data)
        data["jobs"]["kind-rollout"] = 5678
        live = lab_markdown.render(validate(KUBE, data))
        self.assertIn("/actions/runs/120/job/5678", live)
        self.assertIn("48/48 Service requests", live)
        self.assertIn("HTTP 503", live)
        self.assertNotIn("separately in a local kind cluster", live)
        self.assertNotIn("cold-start", live.lower())
        data["metrics"].update(load_requests=1620, load_ms=81000, p95_ms=7,
                               gap_ms=70, cold_requests=30)
        loaded = lab_markdown.render(validate(KUBE, data))
        self.assertIn("targeted 20 requests per second and counted", loaded)
        for detail in ("48/48 Service requests", "1620 requests", "first valid v1 response",
                       "0 errors", "81.000 s", "7 ms", "70 ms", "30 cold-start attempts"):
            self.assertIn(detail, loaded)
        data["metrics"].update(load_requests=8099, target_rps=100, actual_rps_x100=9999)
        higher = lab_markdown.render(validate(KUBE, data))
        for detail in ("targeted 100 requests per second", "99.99 requests/s", "8099 requests",
                       "48/48 Service requests", "0 errors", "30 cold-start attempts", "7 ms", "70 ms"):
            self.assertIn(detail, higher)
        self.assertNotIn("targeted 20", higher)
        data["metrics"].update(load_requests=40499, cold_requests=1500,
                               target_rps=500, actual_rps_x100=49999)
        peak = lab_markdown.render(validate(KUBE, data))
        for detail in ("targeted 500 requests per second", "499.99 requests/s", "40499 requests",
                       "48/48 Service requests", "0 errors", "1500 cold-start attempts", "7 ms", "70 ms"):
            self.assertIn(detail, peak)
        data["metrics"].update(load_requests=81000, cold_requests=3000,
                               target_rps=1000, actual_rps_x100=100000)
        current = lab_markdown.render(validate(KUBE, data))
        for detail in ("targeted 1000 requests per second", "1000.00 requests/s", "81000 requests",
                       "48/48 Service requests", "0 errors", "3000 cold-start attempts", "7 ms", "70 ms"):
            self.assertIn(detail, current)

    @patch.dict(os.environ, GITHUB_EVENT_NAME="workflow_dispatch")
    @patch.object(ci, "api")
    def test_select_latest_success_only_from_trusted_main(self, api):
        excluded = [{"event": "pull_request"}, {"head_branch": "dev"}, {"status": "in_progress"},
                    {"conclusion": "failure"}, {"head_repository": None},
                    {"head_repository": {"full_name": "other/repo"}}, {"path": "other.yml"}]
        wanted = run_info(run_attempt=2, event="workflow_dispatch")
        api.return_value = {"workflow_runs": [
            run_info(run_number=13, **bad) for bad in excluded
        ] + [run_info(), wanted, run_info(run_number=11, run_attempt=3)]}
        self.assertEqual(ci.latest(RELEASE), wanted)

    @patch.object(ci, "collect", side_effect=AssertionError("unexpected download"))
    def test_cache_survives_expired_logs_and_prevents_regressions(self, _collect):
        previous = sample()
        self.assertIs(ci.current_result(RELEASE, run_info(), previous), previous)
        for newer in ({"number": 13}, {"attempt": 2}):
            with self.assertRaises(ValueError):
                ci.current_result(RELEASE, run_info(), previous | newer)

    @patch.object(ci, "api")
    def test_unsuccessful_or_incomplete_jobs_stop_publication(self, api):
        job = dict(id=1234, run_id=120, name="test", conclusion="skipped")
        for jobs in ([], [job], [job | {"run_id": 121, "conclusion": "success"}]):
            api.return_value = dict(total_count=len(jobs), jobs=jobs)
            with self.assertRaises(ValueError):
                ci.collect(RELEASE, run_info())

    def test_digest_and_filename_are_checked_before_reading_the_report(self):
        for name in (".run/drill.json", "drill.json", "../drill.json"):
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w") as archive:
                archive.writestr(name, '{"ok": true}')
            data = buf.getvalue()
            digest = "sha256:" + hashlib.sha256(data).hexdigest()
            with self.assertRaises(ValueError):
                ci.unpack_drill(data, "sha256:wrong")
            if name.startswith(".."):
                with self.assertRaises(ValueError):
                    ci.unpack_drill(data, digest)
            else:
                self.assertEqual(ci.unpack_drill(data, digest), {"ok": True})

    def test_bad_metadata_cannot_change_links(self):
        for changes in ({"run": True}, {"sha": "abc"}, {"jobs": {"test": 0}},
                        {"repo": "other"}, {"workflow": "../other.yml"},
                        {"actions": {"checkout": "1.2.3\n# heading"}}):
            with self.assertRaises(ValueError):
                validate(RELEASE, sample() | changes)

    def test_only_the_marked_section_changes(self):
        data = validate(RELEASE, sample())
        body = lab_markdown.render(data)
        self.assertIn("all 8 tests", body)
        self.assertIn("/actions/runs/120/job/1234", body)
        initial = "# Intro\n" + block("results", "previous") + "\nLocal results\n"
        rendered = update(initial, "results", body)
        self.assertEqual(rendered, initial.replace("previous", body))
        self.assertEqual(rendered, update(rendered, "results", body))
        for bad in ("", initial * 2, block("results", initial)):
            with self.assertRaises(ValueError):
                update(bad, "results", body)


if __name__ == "__main__":
    unittest.main()
