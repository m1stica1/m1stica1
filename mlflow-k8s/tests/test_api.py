import os
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.api import app


MODEL = {"kind": "baseline", "intercept": 7.0, "weights": [0.012345]}
INFO = {"version": 7, "kind": "baseline", "run_id": "test-run"}
JOB = {"input_mb": 10, "workers": 2, "queue_depth": 4}


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, {"MODEL_VERSION": "7"}))
        self.load = self.enterContext(patch("app.api.load_version", return_value=(MODEL, "test-run")))

    def test_pinned_once_per_worker(self):
        self.load.assert_not_called()
        with TestClient(app) as client:
            self.load.assert_called_once_with(7)
            os.environ["MODEL_VERSION"] = "8"
            self.assertEqual(client.get("/livez").status_code, 200)
            self.assertEqual(client.get("/readyz").json(), INFO)
            for _ in range(2):
                result = client.post("/predict", json=JOB)
                self.assertEqual(result.status_code, 200)
                self.assertEqual(result.json(), {**INFO, "seconds": 7.123})
        self.load.assert_called_once_with(7)

    def test_inclusive_bounds(self):
        with TestClient(app) as client:
            for mb, workers, depth in ((1, 1, 0), (8192, 32, 100)):
                body = dict(input_mb=mb, workers=workers, queue_depth=depth)
                self.assertEqual(client.post("/predict", json=body).status_code, 200)

    def test_rejects_bad_types_bounds_and_artifact_overrides(self):
        with TestClient(app) as client:
            for field, values in {
                "input_mb": (0, 8193, "5", True, 1.0),
                "workers": (0, 33, "1", False, 2.5),
                "queue_depth": (-1, 101, "0", False, None),
                "artifact": (MODEL,),
                "version": (8,),
            }.items():
                for value in values:
                    with self.subTest(field=field, value=value):
                        result = client.post("/predict", json={**JOB, field: value})
                        self.assertEqual(result.status_code, 422)
            self.assertEqual(client.post("/predict", json={}).status_code, 422)

    def assert_unavailable(self):
        with TestClient(app) as client:
            self.assertEqual(client.get("/livez").status_code, 200)
            for response in (client.get("/readyz"), client.post("/predict", json=JOB),
                             client.post("/predict", json={})):
                self.assertEqual(response.status_code, 503)
                self.assertEqual(response.json(), {"detail": "Model unavailable"})

    def test_no_default_or_invalid_pin(self):
        for pin in (None, "", "0", "-1", "1.5", "latest"):
            with self.subTest(pin=pin):
                if pin is None:
                    os.environ.pop("MODEL_VERSION", None)
                else:
                    os.environ["MODEL_VERSION"] = pin
                self.assert_unavailable()
        self.load.assert_not_called()

    def test_failed_reload_does_not_reuse_previous_runtime(self):
        with TestClient(app) as client:
            self.assertEqual(client.get("/readyz").status_code, 200)
        self.load.reset_mock()
        self.load.side_effect = RuntimeError("internal registry details")
        self.assert_unavailable()
        self.load.assert_called_once_with(7)

    def test_invalid_artifact_blocks_readiness(self):
        self.load.return_value = ({"kind": "candidate", "weights": []}, "test-run")
        self.assert_unavailable()
        self.load.assert_called_once_with(7)
