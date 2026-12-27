"""Serve one pinned registry version for the lifetime of a worker."""

import logging
import os
from contextlib import asynccontextmanager
from dataclasses import dataclass

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from app.model import predict, validate
from app.registry import load_version


class Job(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    input_mb: int = Field(ge=1, le=8192)
    workers: int = Field(ge=1, le=32)
    queue_depth: int = Field(ge=0, le=100)


class ModelInfo(BaseModel):
    version: int
    kind: str
    run_id: str


class Estimate(ModelInfo):
    seconds: float


@dataclass(frozen=True)
class Runtime:
    artifact: dict
    info: ModelInfo


def load_runtime() -> Runtime:
    pin = os.environ["MODEL_VERSION"]
    if not pin.isascii() or not pin.isdecimal() or int(pin) < 1:
        raise ValueError("MODEL_VERSION must be a positive integer")
    version = int(pin)
    artifact, run_id = load_version(version)
    validate(artifact)
    if not isinstance(run_id, str) or not run_id.strip():
        raise ValueError("Missing run identifier")
    return Runtime(artifact, ModelInfo(version=version, kind=artifact["kind"], run_id=run_id))


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        runtime = load_runtime()
    except Exception as exc:
        # A failed startup must leave liveness available without a fallback model.
        logging.getLogger(__name__).error("Model unavailable (%s)", type(exc).__name__)
        runtime = None
    yield {"runtime": runtime}


app = FastAPI(title="Batch completion estimator", lifespan=lifespan)


@app.middleware("http")
async def require_model(request: Request, call_next):
    # Check before decoding the body, even if a prediction request is malformed.
    if request.url.path in ("/readyz", "/predict") and getattr(request.state, "runtime", None) is None:
        return JSONResponse({"detail": "Model unavailable"}, status_code=503)
    return await call_next(request)


@app.get("/livez")
def live():
    return {"status": "ok"}


@app.get("/readyz")
def ready(request: Request) -> ModelInfo:
    return request.state.runtime.info


@app.post("/predict")
def estimate(job: Job, request: Request) -> Estimate:
    runtime = request.state.runtime
    seconds = predict(runtime.artifact, job.input_mb, job.workers, job.queue_depth)
    return Estimate(**runtime.info.model_dump(), seconds=round(seconds, 3))
