import json
import unittest
from unittest.mock import patch

from service.model import DAY, HOLDOUT_MINUTES, TRAIN_MINUTES, evaluate, predict, train

KINDS = ("baseline", "seasonal", "underfit")


class ModelTests(unittest.TestCase):
    def test_training_and_scoring_use_disjoint_windows(self):
        self.assertEqual(TRAIN_MINUTES, range(0, 10080, 15))
        self.assertEqual(HOLDOUT_MINUTES, range(10080, 12960, 15))
        for kind in KINDS:
            with self.subTest(kind=kind), patch("service.model._observed_load", return_value=80.0) as load:
                model = train(kind)
                self.assertEqual([c.args[0] for c in load.call_args_list], list(TRAIN_MINUTES))
                load.reset_mock()
                evaluate(model)
                self.assertEqual([c.args[0] for c in load.call_args_list], list(HOLDOUT_MINUTES))

    def test_models_learn_a_replacement_signal(self):
        # A slope of 2 req/s per day is absent from both mean-based models.
        with patch("service.model._observed_load", side_effect=lambda t: 60 + 2 * t / DAY):
            seasonal = train("seasonal")
            baseline = train("baseline")
            underfit = train("underfit")
        for t in (0, 321, 8 * DAY):
            self.assertAlmostEqual(predict(seasonal, t), 60 + 2 * t / DAY)
        self.assertEqual(predict(baseline, 0), predict(baseline, DAY))
        self.assertGreater(predict(baseline, 1380), predict(baseline, 0))
        self.assertEqual(predict(underfit, 0), predict(underfit, 1380))

    def test_artifacts_are_reproducible_after_json_round_trip(self):
        for kind in KINDS:
            with self.subTest(kind=kind):
                artifact = json.loads(json.dumps(train(kind), allow_nan=False))
                self.assertEqual(artifact, train(kind))
                self.assertGreater(predict(artifact, 9 * DAY), 0)
                json.dumps(evaluate(artifact), allow_nan=False)

    def test_absolute_errors_and_nearest_rank_p95(self):
        # Absolute errors 1 through 192 have mean 96.5 and rank-183 p95.
        observations = [200 + (-1) ** i * i for i in range(1, 193)]
        with patch("service.model._observed_load", side_effect=observations):
            result = evaluate({"kind": "underfit", "mean": 200.0})
        self.assertEqual(result, {"mae": 96.5, "p95_abs_error": 183.0, "samples": 192})

    def test_holdout_separates_improvement_from_regression(self):
        baseline, seasonal, underfit = [evaluate(train(kind)) for kind in KINDS]
        self.assertLess(seasonal["mae"], 0.6 * baseline["mae"])
        self.assertLess(seasonal["p95_abs_error"], 8)
        self.assertGreater(underfit["mae"], 3 * baseline["mae"])
        self.assertGreater(underfit["p95_abs_error"], 30)

    def test_unknown_kinds_fail_closed(self):
        with self.assertRaises(ValueError):
            train("unknown")
        with self.assertRaises(ValueError):
            predict({"kind": "unknown"}, 0)


if __name__ == "__main__":
    unittest.main()
