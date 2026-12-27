import json
import unittest
from unittest.mock import patch

from app.model import _job, fit, predict, score, validate


class BatchTimeTests(unittest.TestCase):
    def test_artifacts_survive_json_round_trip(self):
        for kind in ("baseline", "candidate"):
            artifact = json.loads(json.dumps(fit(kind), allow_nan=False))
            self.assertIsNone(validate(artifact))
            self.assertEqual(artifact, fit(kind))
            self.assertGreater(predict(artifact, 1, 1, 0), 0)
            self.assertGreater(predict(artifact, 8192, 32, 100), 0)

    def test_fitting_and_scoring_access_separate_job_ids(self):
        for kind in ("baseline", "candidate"):
            with patch("app.model._job", wraps=_job) as job:
                model = fit(kind)
                self.assertEqual([c.args[0] for c in job.call_args_list], list(range(480)))
                job.reset_mock()
                score(model)
                self.assertEqual([c.args[0] for c in job.call_args_list], list(range(480, 600)))

    def test_fit_recovers_changed_costs_from_observations(self):
        for kind in ("baseline", "candidate"):
            def replacement(index):
                inputs, _ = _job(index)
                mb, workers, depth = inputs
                seconds = 12 + 0.02 * mb
                if kind == "candidate":
                    seconds += 0.2 * mb / workers + 0.5 * workers + 1.5 * depth
                return inputs, seconds

            with patch("app.model._job", side_effect=replacement):
                artifact = fit(kind)
                self.assertAlmostEqual(artifact["intercept"], 12)
                self.assertLess(score(artifact)["mae"], 1e-6)

    def test_candidate_tracks_worker_count_and_queue(self):
        baseline, candidate = fit("baseline"), fit("candidate")
        self.assertEqual(predict(baseline, 2048, 1, 0), predict(baseline, 2048, 4, 50))
        normal = predict(candidate, 2048, 4, 3)
        self.assertLess(normal, predict(candidate, 2048, 1, 3))
        self.assertLess(normal, predict(candidate, 2048, 4, 50))
        report = score(candidate)
        self.assertEqual(report["samples"], 120)
        self.assertLess(report["mae"], score(baseline)["mae"] * 0.1)
        self.assertLess(report["p95_abs_error"], 5)

    def test_malformed_model_never_reaches_inference(self):
        model = fit("baseline")
        invalid = [
            None, {}, {**model, "kind": "other"}, {**model, "kind": "candidate"},
            {**model, "extra": 0}, {**model, "intercept": 0},
            {**model, "weights": "invalid"}, {**model, "weights": []},
        ]
        invalid.extend({**model, "weights": [x]} for x in
                       [None, True, -0.5, float("inf"), float("nan"), 10**400])
        for artifact in invalid:
            with self.subTest(artifact=artifact):
                with self.assertRaises(ValueError):
                    validate(artifact)
                with self.assertRaises(ValueError):
                    predict(artifact, 2048, 4, 3)
        with self.assertRaises(ValueError):
            fit("other")

    def test_request_ranges_reject_booleans_and_non_integers(self):
        model = fit("candidate")
        for inputs in [(0, 4, 0), (8193, 4, 0), (1, 0, 0), (1, 33, 0),
                       (1, 4, -1), (1, 4, 101), (True, 1, 0), (1, 4.0, 0), (1, 4, "3")]:
            with self.subTest(inputs=inputs), self.assertRaises(ValueError):
                predict(model, *inputs)


if __name__ == "__main__":
    unittest.main()
