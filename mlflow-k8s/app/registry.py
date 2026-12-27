"""Link model versions to finished MLflow runs and checked JSON coefficients."""

import hashlib
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from mlflow import MlflowClient

from app.model import validate


NAME = "batch-completion-seconds"


def client():
    uri = os.environ["MLFLOW_TRACKING_URI"]
    return MlflowClient(tracking_uri=uri, registry_uri=uri)


def register(store, run_id, digest):
    run = store.get_run(run_id)
    if run.info.status != "FINISHED":
        raise ValueError("Only finished runs can be registered")
    entry = store.create_model_version(
        name=NAME, run_id=run_id, source=run.info.artifact_uri.rstrip("/") + "/model",
        tags={"sha256": digest, "format": "batch-json-v1"},
    )
    return int(entry.version)


def load_version(version: int) -> tuple[dict, str]:
    store = client()
    entry = store.get_model_version(NAME, str(version))
    if (entry.status != "READY" or int(entry.version) != version or
            not entry.run_id or entry.tags.get("format") != "batch-json-v1"):
        raise ValueError("Invalid registry entry")
    run = store.get_run(entry.run_id)
    expected = run.info.artifact_uri.rstrip("/") + "/model"
    if run.info.status != "FINISHED" or entry.source != expected:
        raise ValueError("Registry source does not match the finished run")
    with TemporaryDirectory() as tmp:
        path = store.download_artifacts(entry.run_id, "model/model.json", tmp)
        data = Path(path).read_bytes()
    if hashlib.sha256(data).hexdigest() != entry.tags.get("sha256"):
        raise ValueError("Model content differs from registration")
    artifact = json.loads(data)
    validate(artifact)
    return artifact, entry.run_id
