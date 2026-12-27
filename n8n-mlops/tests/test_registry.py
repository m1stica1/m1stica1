import unittest

from service.model import predict, train
from service.registry import Conflict, Registry


class RegistryTests(unittest.TestCase):
    def setUp(self):
        self.db = Registry()

    def test_staging_keeps_baseline_live(self):
        candidate = self.db.stage("seasonal")
        self.assertEqual(self.db.active, 0)
        self.assertEqual(candidate["kind"], "seasonal")
        self.assertNotEqual(candidate["id"], self.db.active)
        self.assertAlmostEqual(self.db.forecast(12960), predict(train("baseline"), 12960))
        metrics, limits = candidate["metrics"], candidate["limits"]
        self.assertEqual(metrics["samples"], limits["samples"])
        self.assertLess(metrics["mae"], limits["mae"])
        self.assertLess(metrics["p95_abs_error"], limits["p95_abs_error"])

    def test_verify_requires_completed_drill(self):
        with self.assertRaises(Conflict):
            self.db.verify()
        good = self.db.stage("seasonal")
        self.db.decide(good["id"], "promote")
        with self.assertRaises(Conflict):
            self.db.verify()
        bad = self.db.stage("underfit")
        self.assertGreater(bad["metrics"]["mae"], bad["limits"]["mae"])
        self.db.decide(bad["id"], "reject")
        self.assertEqual(self.db.active, good["id"])
        self.assertAlmostEqual(self.db.forecast(12960), predict(train("seasonal"), 12960))
        self.assertEqual(self.db.verify()["status"], "PASS")

    def test_registry_rechecks_both_verdicts(self):
        for kind, wrong, correct in (
            ("underfit", "promote", "reject"),
            ("seasonal", "reject", "promote"),
        ):
            with self.subTest(kind=kind):
                candidate = self.db.stage(kind)
                with self.assertRaises(Conflict):
                    self.db.decide(candidate["id"], wrong)
                self.assertEqual(self.db.active, 0)
                self.db.decide(candidate["id"], correct)

    def test_duplicate_delivery_cannot_add_a_rollback_step(self):
        key = self.db.stage("seasonal")["id"]
        self.db.decide(key, "promote")
        self.db.decide(key, "promote")
        with self.assertRaises(Conflict):
            self.db.decide(key, "reject")
        self.assertEqual(self.db.active, key)
        self.db.rollback()
        self.assertEqual(self.db.active, 0)

    def test_rejected_candidate_cannot_be_promoted_on_retry(self):
        key = self.db.stage("underfit")["id"]
        self.db.decide(key, "reject")
        self.db.decide(key, "reject")
        with self.assertRaises(Conflict):
            self.db.decide(key, "promote")
        self.assertEqual(self.db.active, 0)
        with self.assertRaises(Conflict):
            self.db.rollback()

    def test_pending_decision_expires_after_active_model_changes(self):
        first = self.db.stage("seasonal")
        pending = self.db.stage("underfit")
        self.db.decide(first["id"], "promote")
        with self.assertRaises(Conflict):
            self.db.decide(pending["id"], "reject")
        self.assertEqual(self.db.active, first["id"])

    def test_rollback_restores_predictions_and_invalidates_verification(self):
        before = self.db.forecast(13000)
        with self.assertRaises(Conflict):
            self.db.rollback()
        self.db.decide(self.db.stage("seasonal")["id"], "promote")
        self.db.decide(self.db.stage("underfit")["id"], "reject")
        self.db.rollback()
        self.assertEqual(self.db.active, 0)
        self.assertAlmostEqual(self.db.forecast(13000), before)
        with self.assertRaises(Conflict):
            self.db.verify()


if __name__ == "__main__":
    unittest.main()
