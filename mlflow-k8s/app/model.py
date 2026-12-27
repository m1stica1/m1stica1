"""Local batch completion estimates, measured from submission to finish."""

import math
import random
from statistics import fmean, quantiles

TRAIN = range(480)
HOLDOUT = range(480, 600)
WIDTH = {"baseline": 1, "candidate": 4}


def _job(index):
    """One submission every 15 minutes. A daily queue cycle affects wait time."""
    rng = random.Random(35100 + index)
    mb = rng.randint(1, 8192)
    workers = rng.randint(1, 32)
    peak = 0.5 + 0.5 * math.sin(math.tau * index / 96)
    depth = round(65 * peak) + rng.randint(0, 35)
    # Serial I/O, parallel compute, worker startup and a nonlinear queue delay.
    seconds = (7 + 0.018 * mb + 0.092 * mb / workers + 0.25 * workers
               + 0.45 * depth + 0.002 * depth**2 + rng.uniform(-2, 2))
    return (mb, workers, depth), seconds


def _features(kind, mb, workers, depth):
    return (mb,) if kind == "baseline" else (mb, mb / workers, workers, depth)


def validate(artifact: dict) -> None:
    """Check the schema and physical bounds before accepting a JSON model."""
    if type(artifact) is not dict or set(artifact) != {"kind", "intercept", "weights"}:
        raise ValueError("Expected kind, intercept and weights")
    kind, weights = artifact["kind"], artifact["weights"]
    if type(kind) is not str or kind not in WIDTH:
        raise ValueError("Unknown model kind")
    if type(weights) is not list or len(weights) != WIDTH[kind]:
        raise ValueError("Unexpected coefficient count")
    # Bounds also exclude infinities, NaN and integers too large for a float.
    if any(type(x) not in (int, float) or not 0 <= x <= 3600
           for x in [artifact["intercept"], *weights]):
        raise ValueError("Invalid model parameter")
    if artifact["intercept"] == 0:
        raise ValueError("Expected positive startup time")


def fit(kind: str) -> dict:
    """Fit least squares by coordinate descent on centered feature columns."""
    if type(kind) is not str or kind not in WIDTH:
        raise ValueError("Unknown model kind")
    jobs = [_job(i) for i in TRAIN]
    columns = list(zip(*(_features(kind, *x) for x, _ in jobs)))
    means = list(map(fmean, columns))
    centered = [[x - m for x in col] for col, m in zip(columns, means)]
    norms = [math.sumprod(col, col) for col in centered]
    y_mean = fmean(y for _, y in jobs)
    residual = [y - y_mean for _, y in jobs]
    weights = [0.0] * len(columns)
    for _ in range(32):
        for j, col in enumerate(centered):
            step = math.sumprod(col, residual) / norms[j]
            weights[j] += step
            residual = [e - step * x for e, x in zip(residual, col)]
    intercept = y_mean - math.sumprod(means, weights)
    artifact = {"kind": kind, "intercept": intercept, "weights": weights}
    validate(artifact)
    return artifact


def predict(artifact: dict, input_mb: int, workers: int, queue_depth: int) -> float:
    validate(artifact)
    for x, low, high in ((input_mb, 1, 8192), (workers, 1, 32), (queue_depth, 0, 100)):
        if type(x) is not int or not low <= x <= high:
            raise ValueError(f"Expected an integer between {low} and {high}")
    row = _features(artifact["kind"], input_mb, workers, queue_depth)
    return float(artifact["intercept"] + math.sumprod(row, artifact["weights"]))


def score(artifact: dict) -> dict:
    """Evaluate absolute error in seconds on later jobs, including queue time."""
    errors = []
    for i in HOLDOUT:
        inputs, actual = _job(i)
        errors.append(abs(predict(artifact, *inputs) - actual))
    return {
        "mae": fmean(errors),
        "p95_abs_error": quantiles(errors, n=20, method="inclusive")[-1],
        "samples": len(errors),
    }
