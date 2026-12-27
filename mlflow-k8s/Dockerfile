FROM python:3.12-slim@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76 AS base
WORKDIR /service
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HOME=/tmp \
    MLFLOW_ENABLE_TELEMETRY=false DO_NOT_TRACK=1
COPY requirements.txt .
RUN pip install --no-cache-dir --disable-pip-version-check -r requirements.txt && pip check
COPY app/*.py ./app/
USER 10001:10001

FROM base AS test
COPY drill.py .
COPY monitoring/alertmanager.yml ./monitoring/
COPY tests/*.py ./tests/
CMD ["python", "-m", "unittest", "discover", "-s", "tests", "-v"]

FROM base AS runtime
CMD ["uvicorn", "app.api:app", "--host", "0.0.0.0", "--port", "8000"]
