import os
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from prometheus_client.parser import text_string_to_metric_families

from app.api import app


JOB = {"input_mb": 10, "workers": 2, "queue_depth": 4}
MODEL = {"kind": "baseline", "intercept": 7.0, "weights": [0.012345]}
REQUESTS = "batch_predict_requests_total"
LATENCY = "batch_predict_duration_seconds"
ESTIMATE = "batch_prediction_seconds"


class MetricsTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, {"MODEL_VERSION": "7"}))
        self.load = self.enterContext(patch("app.api.load_version", return_value=(MODEL, "private-run")))

    def scrape(self, client, version="7"):
        response = client.get("/metrics")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.headers["content-type"].startswith("text/plain"))
        self.assertNotIn("private-run", response.text)
        values = {}
        for family in text_string_to_metric_families(response.text):
            for sample in family.samples:
                self.assertEqual(sample.labels["version"], version)
                self.assertLessEqual(set(sample.labels), {"version", "status", "le"})
                key = (sample.name, sample.labels.get("status"), sample.labels.get("le"))
                values[key] = sample.value
        return values

    def test_only_prediction_posts_are_counted(self):
        with TestClient(app) as client:
            client.get("/livez")
            client.get("/readyz")
            client.get("/predict")
            client.post("/other")
            self.scrape(client)
            samples = self.scrape(client)
        self.assertEqual(samples["batch_model_ready", None, None], 1)
        statuses = {status: value for (name, status, _), value in samples.items() if name == REQUESTS}
        self.assertEqual(statuses, {"200": 0, "422": 0, "503": 0, "500": 0})
        for metric in (LATENCY, ESTIMATE):
            self.assertEqual(samples[metric + "_count", None, None], 0)

    def test_latency_covers_all_responses_but_only_success_yields_a_prediction(self):
        with TestClient(app, raise_server_exceptions=False) as client:
            result = client.post("/predict", json=JOB)
            self.assertEqual(result.status_code, 200)
            self.assertEqual(client.post("/predict", json={}).status_code, 422)
            with patch("app.api.predict", side_effect=RuntimeError("test failure")):
                self.assertEqual(client.post("/predict", json=JOB).status_code, 500)
            samples = self.scrape(client)
        for code in ("200", "422", "500"):
            self.assertEqual(samples[REQUESTS, code, None], 1)
        self.assertEqual(samples[LATENCY + "_count", None, None], 3)
        self.assertGreater(samples[LATENCY + "_sum", None, None], 0)
        self.assertEqual(samples[ESTIMATE + "_count", None, None], 1)
        self.assertAlmostEqual(samples[ESTIMATE + "_sum", None, None], result.json()["seconds"])

    def test_missing_model_stays_scrapable_under_requested_version(self):
        os.environ["MODEL_VERSION"] = "9999"
        self.load.side_effect = LookupError("version unavailable")
        with TestClient(app) as client:
            self.assertEqual(client.get("/readyz").status_code, 503)
            self.assertEqual(client.post("/predict", json=JOB).status_code, 503)
            samples = self.scrape(client, "9999")
        self.assertEqual(samples["batch_model_ready", None, None], 0)
        self.assertEqual(samples[REQUESTS, "503", None], 1)
        self.assertEqual(samples[LATENCY + "_count", None, None], 1)
        self.assertEqual(samples[ESTIMATE + "_count", None, None], 0)

    def test_invalid_pin_is_never_used_as_a_label(self):
        os.environ["MODEL_VERSION"] = "private-run"
        with TestClient(app) as client:
            samples = self.scrape(client, "unknown")
        self.load.assert_not_called()
        self.assertEqual(samples["batch_model_ready", None, None], 0)
