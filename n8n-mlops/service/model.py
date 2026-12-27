"""Fit and score service load forecasts in requests per second.

Minute zero is midnight on the first synthetic day. All input features are
known from the clock, so a forecast never depends on future observations.
"""

from math import ceil, cos, sin, sqrt, sumprod, tau
from random import Random
from statistics import fmean

DAY = 1440
TRAIN_MINUTES = range(0, 7 * DAY, 15)
HOLDOUT_MINUTES = range(7 * DAY, 9 * DAY, 15)


def _observed_load(minute: int) -> float:
    # A growing service with recurring peaks and independent, repeatable noise.
    day = minute / DAY
    phase = tau * day
    return (
        124 + 1.1 * day
        + 34 * sin(phase - 1.6)
        + 12 * sin(2 * phase + 0.9)
        + 2.5 * sin(3 * phase - 0.7)
        + Random(41752 + minute).gauss(0, 2.4)
    )


def _features(minute: int) -> tuple[float, ...]:
    # Deliberately omit the third harmonic to leave some model error.
    phase = tau * (minute % DAY) / DAY
    return (1.0, minute / DAY, sin(phase), cos(phase), sin(2 * phase), cos(2 * phase))


def _least_squares(rows, observations) -> list[float]:
    """Solve Xw = y by a small QR factorization and back substitution."""
    columns = list(zip(*rows, strict=True))
    size = len(columns)
    q = []
    r = [[0.0] * size for _ in columns]
    for j, column in enumerate(columns):
        residual = list(column)
        for i, unit in enumerate(q):
            r[i][j] = sumprod(unit, residual)
            residual = [x - r[i][j] * u for x, u in zip(residual, unit)]
        r[j][j] = sqrt(sumprod(residual, residual))
        if r[j][j] < 1e-10:
            raise ValueError("Dependent feature columns")
        q.append([x / r[j][j] for x in residual])

    weights = [0.0] * size
    for i in reversed(range(size)):
        weights[i] = (sumprod(q[i], observations) - sumprod(r[i], weights)) / r[i][i]
    return weights


def train(kind: str) -> dict:
    """Return a JSON-compatible artifact fitted on the first seven days."""
    if kind not in ("baseline", "seasonal", "underfit"):
        raise ValueError(f"Unknown model kind: {kind}")
    values = [_observed_load(t) for t in TRAIN_MINUTES]
    if kind == "underfit":
        # An intercept-only regression misses the entire daily cycle.
        return {"kind": kind, "mean": fmean(values)}
    if kind == "baseline":
        buckets = [[] for _ in range(24)]
        for minute, value in zip(TRAIN_MINUTES, values):
            buckets[minute // 60 % 24].append(value)
        return {"kind": kind, "hourly": [fmean(bucket) for bucket in buckets]}
    rows = [_features(t) for t in TRAIN_MINUTES]
    return {"kind": kind, "weights": _least_squares(rows, values)}


def predict(model: dict, minute: int) -> float:
    """Forecast req/s at an integer minute offset from the same origin."""
    if model["kind"] == "baseline":
        return model["hourly"][minute // 60 % 24]
    if model["kind"] == "underfit":
        return model["mean"]
    if model["kind"] == "seasonal":
        return sumprod(_features(minute), model["weights"])
    raise ValueError(f"Unknown model kind: {model['kind']}")


def evaluate(model: dict) -> dict:
    """Measure holdout MAE and nearest-rank p95 absolute error in req/s."""
    errors = sorted(abs(predict(model, t) - _observed_load(t)) for t in HOLDOUT_MINUTES)
    return {
        "mae": fmean(errors),
        "p95_abs_error": errors[ceil(0.95 * len(errors)) - 1],
        "samples": len(errors),
    }
