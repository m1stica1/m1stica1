# Model releases with n8n

Which model should forecast the next day's service load? An [n8n workflow](workflow.json)
evaluates two challengers in sequence. It promotes a seasonal regression, rejects
a weaker replacement and verifies which version is serving. A separate check
then rolls back the release and confirms that the prediction changes.

![Held-out forecast. Seasonal regression reduced MAE to 2.36 requests per second, compared with 5.16 for the hourly baseline and 21.86 for the constant mean.](evidence/forecast.svg)

[Recorded decision report](evidence/release.json) · [Training and scoring](service/model.py) · [Registry](service/registry.py) · [Acceptance check](verify.mjs)

## Run the drill

Use Docker Compose with Linux containers. From the repository root run

```sh
cd n8n-mlops
docker compose up --build --force-recreate --abort-on-container-exit --exit-code-from workflow
```

The first run downloads pinned images. Look for `"status": "PASS"`, a
`promote` receipt, a `reject` receipt and a final rollback to `baseline`.
Both containers stop when the job finishes. Repeat with the same command
to start with a fresh registry. Remove the stopped containers with
`docker compose down -v`.

The [Compose file](compose.yaml) imports the workflow into a temporary n8n
database and runs it through the [n8n CLI](https://docs.n8n.io/hosting/cli-commands/).
There are no published ports, external webhooks, credentials or hosted services.
To inspect the nodes visually, import `workflow.json` into a separate n8n editor.
The HTTP requests expect the internal Compose hostname `registry`.

## Release policy

```mermaid
flowchart LR
    A["Manual trigger"] --> B["List candidates"]
    B --> C{"Next model?"}
    C -->|Yes| D["Train and score"]
    D --> E{"Pass all checks?"}
    E -->|Yes| F["Promote"]
    E -->|No| G["Keep current model"]
    F --> C
    G --> C
    C -->|Done| H["Verify served forecast"]
```

Each candidate must have **192** held-out observations, improve mean absolute
error (MAE) by **at least 10%** over the current model, and keep the 95th
percentile of absolute error at or below **8 requests/s**. The n8n If node
compares the metrics with these limits. The registry independently checks
the decision against its stored scores before changing the active version.

| Forecast | MAE (requests/s) | p95 absolute error | Decision |
| --- | ---: | ---: | --- |
| Hourly mean | 5.157 | 9.778 | Initial baseline |
| Seasonal regression | 2.359 | 5.385 | Promote version 1 |
| Constant mean | 21.858 | 49.043 | Reject version 2, keep version 1 |

The seasonal model reduced MAE by **54.25%** on this synthetic holdout.
Version 1 still predicted 108.963 requests/s at minute 12,960 after the
rejection. The report's `active` field describes the state before rollback.
The final `rollback` field records the restored version.

### What can go wrong?

- **Stale comparison.** A promotion or rollback invalidates pending decisions evaluated against the earlier registry revision.
- **Duplicate delivery.** Repeating the same decision returns its original receipt. A conflicting retry receives HTTP 409.
- **Incorrect branching.** An invalid promotion or rejection returns HTTP 409. A missing decision also fails the final verification.

## Model and test design

The fixture samples synthetic load every 15 minutes. Training uses the first
seven days (672 points). Evaluation uses the following two days (192 points).
The regression fits a trend and two daily Fourier harmonics using least squares.
Only clock features are required at prediction time. The baseline uses hourly
averages. The negative control uses a single mean.

```sh
python -m unittest discover -s tests -v
```

Verified with n8n 2.50.20 in Docker and Python 3.12.16. All [6 model tests](tests/test_model.py)
and [7 registry tests](tests/test_registry.py) passed. The two containers
exited with code 0 after the serving and rollback checks.

This AI-assisted learning lab uses a deterministic synthetic series and a
single in-memory registry. Reusing the same holdout makes the release rule
easy to reproduce. A real forecasting pipeline would need rolling backtests,
fresh evaluation data, durable artifacts and monitored serving.
