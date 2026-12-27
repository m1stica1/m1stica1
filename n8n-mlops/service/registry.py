"""Single-process model registry. One instance represents one release drill."""

from .model import HOLDOUT_MINUTES, evaluate, predict, train


class Conflict(Exception):
    """The decision is inconsistent with the evaluated release."""


class Registry:
    def __init__(self):
        baseline = train("baseline")
        self.models = [baseline]
        self.scores = [evaluate(baseline)]
        self.pending = {}
        self.decisions = {}
        self.history = []
        self.active = 0
        self.revision = 0

    def stage(self, kind):
        if kind not in {"seasonal", "underfit"}:
            raise ValueError("unexpected challenger")
        artifact = train(kind)
        scores = evaluate(artifact)
        limits = {
            "mae": 0.9 * self.scores[self.active]["mae"],
            "p95_abs_error": 8.0,
            "samples": len(HOLDOUT_MINUTES),
        }
        run_id = len(self.models)
        self.models.append(artifact)
        self.scores.append(scores)
        self.pending[run_id] = (self.revision, limits)
        return {"id": run_id, "kind": kind, "metrics": scores.copy(),
                "limits": limits.copy(), "against": self.active}

    def decide(self, run_id, action):
        # A retry returns the original receipt without repeating a promotion.
        if run_id in self.decisions:
            receipt = self.decisions[run_id]
            if receipt["action"] != action:
                raise Conflict("decision already recorded")
            return receipt.copy()
        if run_id not in self.pending:
            raise Conflict("unknown candidate")
        revision, limits = self.pending[run_id]
        if revision != self.revision:
            raise Conflict("active model changed, evaluate again")
        m = self.scores[run_id]
        passes = (m["samples"] == limits["samples"] and m["mae"] <= limits["mae"]
                  and m["p95_abs_error"] <= limits["p95_abs_error"])
        if action != ("promote" if passes else "reject"):
            raise Conflict("workflow decision contradicts stored evaluation")

        before = self.active
        if action == "promote":
            self.history.append(self.active)
            self.active = run_id
            self.revision += 1
        receipt = {"id": run_id, "kind": self.models[run_id]["kind"],
                   "action": action, "before": before, "after": self.active}
        self.decisions[run_id] = receipt
        del self.pending[run_id]
        return receipt.copy()

    def rollback(self):
        if not self.history:
            raise Conflict("no previous active model")
        self.active = self.history.pop()
        self.revision += 1
        return {"active": self.active, "kind": self.models[self.active]["kind"]}

    def forecast(self, minute):
        return predict(self.models[self.active], minute)

    def verify(self):
        rows = list(self.decisions.values())
        if [(r["kind"], r["action"]) for r in rows] != [
            ("seasonal", "promote"), ("underfit", "reject")
        ]:
            raise Conflict("expected exactly one promotion and one rejection")
        if (self.pending or self.active != rows[0]["id"] or
                rows[1]["before"] != self.active or rows[1]["after"] != self.active):
            raise Conflict("the promoted version must still be serving")
        return {
            "status": "PASS", "active": self.active, "model": self.models[self.active]["kind"],
            "forecast_at_minute_12960": round(self.forecast(12960), 3),
            "baseline_mae": self.scores[0]["mae"],
            "decisions": [dict(row, metrics=self.scores[row["id"]].copy()) for row in rows],
        }
