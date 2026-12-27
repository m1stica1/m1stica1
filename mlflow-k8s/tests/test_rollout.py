"""A nonzero kubectl exit code alone is insufficient evidence of isolation."""

import unittest

from drill import failed_candidate


def pod(ip, pin, ready):
    return {
        "metadata": {},
        "spec": {"containers": [{"env": [{"name": "MODEL_VERSION", "value": pin}]}]},
        "status": {"podIP": ip, "conditions": [{"type": "Ready", "status": str(ready)}]},
    }


class IsolationTests(unittest.TestCase):
    def setUp(self):
        self.condition = {"type": "Progressing", "status": "False",
                          "reason": "ProgressDeadlineExceeded"}
        self.deploy = {"status": {"availableReplicas": 2, "updatedReplicas": 1,
                                  "conditions": [self.condition]}}
        self.pods = {"items": [pod("10.0.0.1", "2", True), pod("10.0.0.2", "2", True),
                               pod("10.0.0.3", "9999", False)]}
        self.endpoints = [
            {"addresses": [f"10.0.0.{i}"], "conditions": {"ready": i < 3}} for i in (1, 2, 3)
        ]
        self.slices = {"items": [{"endpoints": self.endpoints}]}

    def check(self):
        return failed_candidate(self.deploy, self.pods, self.slices)

    def test_only_healthy_replicas_routed(self):
        self.assertEqual(self.check(), "10.0.0.3")

    def test_still_progressing(self):
        self.condition.update(status="True", reason="ReplicaSetUpdated")
        with self.assertRaises(RuntimeError):
            self.check()

    def test_failed_release_routed(self):
        self.endpoints[2]["conditions"]["ready"] = True
        with self.assertRaises(RuntimeError):
            self.check()

    def test_healthy_endpoint_missing(self):
        self.endpoints.pop(1)
        with self.assertRaises(RuntimeError):
            self.check()

    def test_healthy_but_wrong_version(self):
        self.pods["items"][0] = pod("10.0.0.1", "1", True)
        with self.assertRaises(RuntimeError):
            self.check()
