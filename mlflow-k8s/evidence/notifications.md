# From a failed prediction to a Telegram alert

**27 December 2026** · [Run locally](../README.md#run-the-drill) · [Telegram setup](../README.md#optional-live-delivery) · [Routing](../monitoring/alertmanager.yml) · [Prometheus rules](../monitoring/rules.yml)

The same two model replicas stayed ready across both incidents. Only the second incident prevented clients from getting predictions. A probe through the Kubernetes Service made the difference visible.

| Event | Loaded workers | Prediction probe | Telegram event |
| --- | ---: | --- | --- |
| A third Pod requests missing version 9999 | 2 | HTTP 200 | FIRING · BatchModelLoadFailed |
| Roll back to version 2 | 2 | HTTP 200 | RESOLVED · BatchModelLoadFailed |
| Make the lab Service select no Pods | 2 | Failed | FIRING · BatchAPIDown |
| Restore the original selector | 2 | HTTP 200 | RESOLVED · BatchAPIDown |

## Live Telegram run

The existing local kind cluster ran Prometheus 3.17.0, Blackbox Exporter 0.30.0 and Alertmanager 0.35.1. Prometheus reloaded its configuration without a restart. The receiver used Telegram's hosted Bot API. Only the destination and credentials differed from the local receiver test.

**Four notifications, zero failures.** The checks correlated Alertmanager's active alerts, notification counters and the probe result after each change. These counters measure the integration's result. They cannot establish whether a recipient read a message.

```text
NOTIFY step=1 receiver=telegram active=BatchModelLoadFailed probe=1 ready=2 sent=1 failed=0
NOTIFY step=2 receiver=telegram active=none probe=1 ready=2 sent=2 failed=0
NOTIFY step=3 receiver=telegram active=BatchAPIDown probe=0 ready=2 sent=3 failed=0
NOTIFY step=4 receiver=telegram active=none probe=1 ready=2 sent=4 failed=0
```

Prometheus samples at two-second intervals showed the model warning firing between 14:19:44 and 14:19:52 UTC. The prediction probe first reported failure at 14:20:00 UTC, then recovered at 14:20:14 UTC. After recovery, the client verified 12 more v2 predictions, all ten Grafana queries returned data and no active alerts remained.

## Repeat without credentials

The default drill uses the same Alertmanager Telegram notifier against a [local HTTP receiver](../app/telegram_stub.py). It accepts only the dummy chat and token, keeps at most 100 messages in memory and omits request URLs from logs. The [delivery check](../app/check_delivery.py) validates each message's status, alert name, severity, version and order. The [rule tests](../monitoring/rules.test.yml) exercise failure and recovery, including loss of the probe itself.

The network path for this test is entirely inside Kubernetes.

```text
FastAPI Pods ── /metrics ───────────┐
                                    ├─ Prometheus ── Alertmanager ── Telegram API stub
Service ── POST /predict ── probe ──┘
```

### Clean cluster run

The full drill passed 35 Python tests, 21 rule expectations and 48 sampled predictions. The runner waited for the baseline API to become ready before starting the monitoring stack. No notification was sent at startup.

```text
Ran 35 tests in 0.919s
OK
NOTIFY step=0 receiver=local active=none probe=1 ready=2 sent=0 failed=0
NOTIFY step=1 receiver=local active=BatchModelLoadFailed probe=1 ready=2 sent=1 failed=0
NOTIFY step=2 receiver=local active=none probe=1 ready=2 sent=2 failed=0
NOTIFY step=3 receiver=local active=BatchAPIDown probe=0 ready=2 sent=3 failed=0
NOTIFY step=4 receiver=local active=none probe=1 ready=2 sent=4 failed=0
PASS: versions 1 -> 2 -> refused 9999 -> restored 2
```

### Example from the local receiver

```text
[FIRING] BatchModelLoadFailed · warning
Batch lab · batch-api · v9999
Model load failed. Check the MLflow registry pin and worker logs.
```
