import hashlib
import json
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from app.registry import load_version
from app.train import qualifies


class RegistryTests(unittest.TestCase):
    def setUp(self):
        self.store = self.enterContext(patch("app.registry.client")).return_value
        self.data = json.dumps({"kind": "baseline", "weights": [0.1], "intercept": 1}).encode()
        self.entry = SimpleNamespace(
            status="READY", version="1", run_id="run-a", source="mlflow-artifacts:/a/model",
            tags={"format": "batch-json-v1", "sha256": hashlib.sha256(self.data).hexdigest()},
        )
        self.store.get_model_version.return_value = self.entry
        self.store.get_run.return_value.info = SimpleNamespace(
            status="FINISHED", artifact_uri="mlflow-artifacts:/a"
        )

        def download(run_id, filename, tmp):
            self.assertEqual((run_id, filename), ("run-a", "model/model.json"))
            path = Path(tmp) / "model.json"
            path.write_bytes(self.data)
            return str(path)

        self.store.download_artifacts.side_effect = download

    def test_round_trip(self):
        self.assertEqual(load_version(1), (json.loads(self.data), "run-a"))

    def test_wrong_source_is_rejected_before_fetching(self):
        self.entry.source = "mlflow-artifacts:/another-run/model"
        with self.assertRaises(ValueError):
            load_version(1)
        self.store.download_artifacts.assert_not_called()

    def test_changed_bytes_fail_closed(self):
        self.data += b" "
        with self.assertRaises(ValueError):
            load_version(1)

    def test_unfinished_run(self):
        self.store.get_run.return_value.info.status = "RUNNING"
        with self.assertRaises(ValueError):
            load_version(1)

    def test_release_thresholds(self):
        base = {"mae": 10}
        new = {"mae": 8, "samples": 120, "p95_abs_error": 10}
        self.assertTrue(qualifies(base, new))
        for bad in ({"mae": 8.001}, {"samples": 119}, {"p95_abs_error": 10.001}):
            self.assertFalse(qualifies(base, new | bad))
