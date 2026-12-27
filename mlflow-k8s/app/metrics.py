"""A private Prometheus registry for a single model-serving worker."""

from prometheus_client import CollectorRegistry, Counter, Gauge, Histogram


class Metrics:
    def __init__(self, version: str, ready: bool):
        self.registry = CollectorRegistry()
        Gauge(
            "batch_model_ready", "The pinned model passed startup validation.",
            ["version"], registry=self.registry,
        ).labels(version).set(int(ready))
        requests = Counter(
            "batch_predict_requests_total", "Prediction requests by HTTP status.",
            ["version", "status"], registry=self.registry,
        )
        self.requests = {code: requests.labels(version, str(code)) for code in (200, 422, 503, 500)}
        self.duration = Histogram(
            "batch_predict_duration_seconds", "HTTP prediction handler latency in seconds.",
            ["version"], registry=self.registry,
            buckets=(0.0005, 0.001, 0.0025, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2, 5),
        ).labels(version)
        self.prediction = Histogram(
            "batch_prediction_seconds", "Estimated job completion time returned to clients.",
            ["version"], registry=self.registry,
            buckets=(10, 30, 60, 90, 120, 150, 180, 240, 300, 450, 600, 900, 1200),
        ).labels(version)
