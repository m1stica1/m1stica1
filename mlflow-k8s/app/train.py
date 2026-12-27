"""Train two models in a new lab. Print version/run IDs for the rollout test."""

import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from app.model import TRAIN, HOLDOUT, fit, score
from app.registry import NAME, client, load_version, register


def qualifies(baseline, candidate):
    return (candidate["samples"] == len(HOLDOUT)
            and candidate["mae"] <= 0.8 * baseline["mae"]
            and candidate["p95_abs_error"] <= 10.0)


def record(store, experiment, kind):
    run_id = store.create_run(experiment, run_name=kind).info.run_id
    try:
        model = fit(kind)
        metrics = score(model)
        store.log_param(run_id, "kind", kind)
        store.log_param(run_id, "train_jobs", len(TRAIN))
        store.log_param(run_id, "holdout_start", HOLDOUT.start)
        for key, value in metrics.items():
            store.log_metric(run_id, key, value)
        data = json.dumps(model, sort_keys=True, allow_nan=False).encode()
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "model.json"
            path.write_bytes(data)
            store.log_artifact(run_id, str(path), "model")
    except Exception:
        store.set_terminated(run_id, status="FAILED")
        raise
    store.set_terminated(run_id)
    return run_id, metrics, hashlib.sha256(data).hexdigest()


def main():
    store = client()
    experiment = store.create_experiment("batch-time")
    store.create_registered_model(NAME)
    summary = {}
    for expected, kind in enumerate(("baseline", "candidate"), 1):
        run_id, metrics, digest = record(store, experiment, kind)
        if expected == 2 and not qualifies(summary["baseline"]["metrics"], metrics):
            raise RuntimeError("Candidate failed the holdout gate")
        version = register(store, run_id, digest)
        if version != expected or load_version(version) != (fit(kind), run_id):
            raise RuntimeError("Version or round-trip mismatch")
        summary[kind] = {"run_id": run_id, "version": version, "metrics": metrics}
    print("RELEASES " + json.dumps(summary, sort_keys=True))


if __name__ == "__main__":
    main()
