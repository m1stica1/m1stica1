"""Reproduce the batch-time release drill on an isolated local kind cluster."""

import argparse
import json
import os
import secrets
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from app.delivery import CREDENTIALS, read_settings, secret

ROOT = Path(__file__).resolve().parent
NODE = ("kindest/node:v1.37.0@sha256:"
        "a1ed56cfb0e7b93589bdf97c8cd566405a265939e3620fc4f5de89adff580ae5")
TRACKING = "ghcr.io/mlflow/mlflow:v3.19.0"
DIGEST = "sha256:a4d5f76fe30e96644497b5d9ec8956364b73f4a5e6164806df1536926437a056"
MONITORS = {
    "alertmanager": ("prom/alertmanager:v0.35.1@sha256:"
                     "4e3d029e69c7f61dd53a2b31a3dc427a2b81736cffca185c0854075e07969e36"),
    "blackbox": ("prom/blackbox-exporter:v0.30.0@sha256:"
                 "a4b19cef2800d1ab47dd77f7feb9cd9295d45419b0354339f45c912358b5286e"),
    "prometheus": ("prom/prometheus:v3.17.0@sha256:"
                   "a6f2ddb4d32d78318cb4b13444db5bc15121785be19b74599ae1067a9a20761c"),
    "grafana": ("grafana/grafana:13.4.1@sha256:"
                "5733544633c2af3000acf7cb689848aaa9a87f8562d15e3f27b3f0f1341263a7"),
}


def run(*args, capture=False, text=None, check=True, env=None, private=False):
    result = subprocess.run(args, cwd=ROOT, input=text, text=True, encoding="utf-8",
                            stdout=subprocess.DEVNULL if private else subprocess.PIPE if capture else None,
                            stderr=subprocess.DEVNULL if private else None,
                            check=check, env=env)
    return result.stdout.strip() if capture else result.returncode


def check_engine():
    for tool in ("kind", "kubectl", "docker"):
        if not shutil.which(tool):
            raise RuntimeError(f"Missing tool: {tool}")
    endpoint = None if os.getenv("DOCKER_CONTEXT") else os.getenv("DOCKER_HOST")
    endpoint = endpoint or run("docker", "context", "inspect", "--format",
                               "{{.Endpoints.docker.Host}}", capture=True)
    if not endpoint.startswith(("unix://", "npipe://")):
        raise RuntimeError("Use a local Docker socket or Windows named pipe")
    platform = run("docker", "info", "--format", "{{.OSType}}/{{.Architecture}}", capture=True)
    if platform not in ("linux/x86_64", "linux/amd64"):
        raise RuntimeError("This drill is pinned to Linux amd64")


def failed_candidate(deploy, pods, slices):
    """Prove a stalled Deployment, the failed pin and the exact ready backend set."""
    status = deploy["status"]
    if not any(c.get("type") == "Progressing" and c.get("status") == "False"
               and c.get("reason") == "ProgressDeadlineExceeded" for c in status["conditions"]):
        raise RuntimeError("Expected ProgressDeadlineExceeded")
    if status.get("availableReplicas") != 2 or status.get("updatedReplicas") != 1:
        raise RuntimeError("Expected two available replicas and one stalled update")
    healthy = set()
    bad = []
    for pod in pods["items"]:
        if pod["metadata"].get("deletionTimestamp"):
            continue
        pin = next(v["value"] for v in pod["spec"]["containers"][0]["env"]
                   if v["name"] == "MODEL_VERSION")
        ready = any(c["type"] == "Ready" and c["status"] == "True"
                    for c in pod["status"]["conditions"])
        ip = pod["status"]["podIP"]
        if ready and pin == "2":
            healthy.add(ip)
        elif not ready and pin == "9999":
            bad.append(ip)
        else:
            raise RuntimeError("Unexpected pod version or readiness")
    routed = {addr for item in slices["items"] for ep in item["endpoints"]
              if ep.get("conditions", {}).get("ready") is True for addr in ep["addresses"]}
    if len(healthy) != 2 or len(bad) != 1 or routed != healthy or bad[0] in routed:
        raise RuntimeError("Ready endpoints must be exactly the two v2 pods")
    return bad[0]


class Lab:
    def __init__(self, name, directory, live=False):
        self.name = name
        self.live = live
        self.config = Path(directory) / "config"
        self.env = dict(os.environ, KUBECONFIG=str(self.config), KIND_EXPERIMENTAL_PROVIDER="docker")
        self.image = "batch-time:" + name
        self.tracking = "batch-tracking:" + name
        self.monitors = {key: f"batch-{key}:{name}" for key in MONITORS}

    def k(self, *args, **kwargs):
        return run("kubectl", "--kubeconfig", str(self.config), "--context", "kind-" + self.name,
                   "-n", "batch-lab", *args, env=self.env, **kwargs)

    def get(self, *args):
        return json.loads(self.k("get", *args, "-o", "json", capture=True))

    def create(self, filename):
        source = (ROOT / "k8s" / filename).read_text(encoding="utf-8")
        rendered = source.replace("batch-time:local", self.image).replace(TRACKING, self.tracking)
        for key, tag in self.monitors.items():
            rendered = rendered.replace(f"batch-{key}:local", tag)
        self.k("create", "-f", "-", text=rendered)

    def load(self, image):
        # Export only the local architecture. Multi-platform indexes may have absent layers.
        with tempfile.TemporaryDirectory() as tmp:
            archive = str(Path(tmp) / "image.tar")
            run("docker", "image", "save", "--platform", "linux/amd64", "-o", archive, image)
            run("kind", "load", "image-archive", archive, "--name", self.name, env=self.env)

    def train(self):
        self.create("train.yaml")
        deadline = time.monotonic() + 200
        while time.monotonic() < deadline:
            status = self.get("job/train").get("status", {})
            if status.get("succeeded") == 1:
                logs = self.k("logs", "job/train", capture=True)
                line = next(s for s in logs.splitlines() if s.startswith("RELEASES "))
                print(line, flush=True)
                return json.loads(line.removeprefix("RELEASES "))
            if status.get("failed"):
                break
            time.sleep(2)
        self.k("logs", "job/train", check=False)
        raise RuntimeError("Training failed or timed out")

    def notifications(self):
        # Send sensitive data only via stdin. Never include it in arguments or annotations.
        self.k("create", "-f", "-", text=json.dumps(secret(self.live)), private=True)
        if not self.live:
            self.create("telegram-stub.yaml")
            self.k("rollout", "status", "deployment/telegram-stub", "--timeout=90s")
        self.k("create", "configmap", "blackbox", "--from-file=monitoring/blackbox.yml")
        for component in ("blackbox", "alertmanager"):
            self.create(component + ".yaml")
            self.k("rollout", "status", "deployment/" + component, "--timeout=90s")
        self.k("exec", "deployment/alertmanager", "--", "amtool", "check-config",
               "/etc/alertmanager/alertmanager.yml")

    def delivered(self, step):
        mode = "live" if self.live else "local"
        self.k("exec", "pod/probe", "--", "python", "-m", "app.check_delivery", str(step), mode)

    def api_outage(self):
        # A fresh lab Service can temporarily select no Pods. Keep both models running.
        selector = self.get("service/batch-api")["spec"]["selector"]
        if selector != {"app": "batch-api"}:
            raise RuntimeError("Unexpected Service selector")
        def route(before, after):
            patch = [{"op": "test", "path": "/spec/selector", "value": before},
                     {"op": "replace", "path": "/spec/selector", "value": after}]
            self.k("patch", "service/batch-api", "--type=json", "-p", json.dumps(patch))
        blocked = {**selector, "drill": "offline"}
        route(selector, blocked)
        try:
            self.delivered(3)
        finally:
            route(blocked, selector)
        self.delivered(4)

    def monitoring(self):
        configs = {
            "prometheus": ["prometheus.yml", "rules.yml", "rules.test.yml"],
            "grafana": ["provider.yaml", "datasource.yaml", "batch.json"],
        }
        for name, files in configs.items():
            self.k("create", "configmap", name,
                   *[f"--from-file=monitoring/{file}" for file in files])
            self.create(name + ".yaml")
        for name in configs:
            self.k("rollout", "status", "deployment/" + name, "--timeout=150s")
        self.k("exec", "deployment/prometheus", "--", "promtool", "check", "config",
               "/etc/prometheus/prometheus.yml")
        self.k("exec", "deployment/prometheus", "--", "promtool", "test", "rules",
               "/etc/prometheus/rules.test.yml")

    def observe(self, stage):
        dashboard = (ROOT / "monitoring/batch.json").read_text(encoding="utf-8")
        self.k("exec", "-i", "pod/probe", "--", "python", "-m", "app.observe", stage,
               text=dashboard)

    def serve(self, runs):
        def probe(kind, bad_ip=None):
            model = runs[kind]
            extra = ["--unready-ip", bad_ip] if bad_ip else []
            self.k("exec", "pod/probe", "--", "python", "-m", "app.probe",
                   "--version", str(model["version"]), "--run-id", model["run_id"], *extra)

        def rollout():
            self.k("rollout", "status", "deployment/batch-api", "--timeout=150s")

        self.create("serve.yaml")
        self.k("wait", "--for=condition=Ready", "pod/probe", "--timeout=90s")
        rollout()
        self.notifications()
        self.monitoring()
        probe("baseline")
        self.observe("baseline")
        self.delivered(0)
        self.k("set", "env", "deployment/batch-api", "MODEL_VERSION=2")
        rollout()
        probe("candidate")
        self.observe("candidate")
        self.k("set", "env", "deployment/batch-api", "MODEL_VERSION=9999")
        status = self.k("rollout", "status", "deployment/batch-api", "--timeout=100s", check=False)
        if status == 0:
            raise RuntimeError("Unknown version incorrectly became ready")
        failed_ip = failed_candidate(
            self.get("deployment/batch-api"), self.get("pods", "-l", "app=batch-api"),
            self.get("endpointslices", "-l", "kubernetes.io/service-name=batch-api"),
        )
        print("Verified stalled update and exactly two ready v2 endpoints", flush=True)
        probe("candidate", failed_ip)
        try:
            self.observe("stalled")
            self.delivered(1)
        finally:
            self.k("rollout", "undo", "deployment/batch-api")
        rollout()
        env = self.get("deployment/batch-api")["spec"]["template"]["spec"]["containers"][0]["env"]
        if not any(v["name"] == "MODEL_VERSION" and v["value"] == "2" for v in env):
            raise RuntimeError("Undo did not restore the v2 pin")
        probe("candidate")
        self.observe("restored")
        self.delivered(2)
        self.api_outage()
        print("PASS: versions 1 -> 2 -> refused 9999 -> restored 2", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--keep", action="store_true", help="retain the cluster for inspection")
    parser.add_argument("--telegram", action="store_true",
                        help="send real alerts and recovery messages to the configured Telegram chat")
    args = parser.parse_args()
    if args.telegram:
        read_settings(CREDENTIALS)
    check_engine()
    name = "batchlab-" + secrets.token_hex(5)
    directory = tempfile.mkdtemp(prefix=name + "-")
    lab = Lab(name, directory, args.telegram)
    test_image = lab.image + "-tests"
    created = False
    tags = []
    print(f"Local cluster: {name} | kubeconfig: {lab.config}", flush=True)
    try:
        run("docker", "build", "--target", "test", "-t", test_image, ".")
        tags.append(test_image)
        run("docker", "run", "--rm", "--network", "none", test_image)
        run("docker", "build", "-t", lab.image, ".")
        tags.append(lab.image)
        pinned = TRACKING + "@" + DIGEST
        run("docker", "pull", "--platform", "linux/amd64", pinned)
        run("docker", "tag", pinned, lab.tracking)
        tags.append(lab.tracking)
        for key, source in MONITORS.items():
            run("docker", "pull", "--platform", "linux/amd64", source)
            run("docker", "tag", source, lab.monitors[key])
            tags.append(lab.monitors[key])
        run("kind", "create", "cluster", "--name", name, "--image", NODE,
            "--kubeconfig", str(lab.config), "--wait", "120s", env=lab.env)
        created = True
        lab.load(lab.tracking)
        lab.k("create", "namespace", "batch-lab")
        lab.create("tracking.yaml")
        for tag in lab.monitors.values():
            lab.load(tag)
        lab.load(lab.image)
        lab.k("rollout", "status", "deployment/mlflow", "--timeout=150s")
        runs = lab.train()
        lab.serve(runs)
    finally:
        if created and args.keep:
            print(f"Retained {name}. Inspect with kubectl --kubeconfig \"{lab.config}\" -n batch-lab get pods")
            for service, ports in (("grafana", "3001:3000"), ("prometheus", "9091:9090"),
                                   ("alertmanager", "9093:9093")):
                print(f'kubectl --kubeconfig "{lab.config}" -n batch-lab port-forward '
                      f'--address 127.0.0.1 svc/{service} {ports}')
            print(f"Cleanup: kind delete cluster --name {name} --kubeconfig \"{lab.config}\"")
        else:
            if created:
                run("kind", "delete", "cluster", "--name", name,
                    "--kubeconfig", str(lab.config), env=lab.env)
            if lab.config.exists():
                lab.config.unlink()
            Path(directory).rmdir()
        if tags:
            run("docker", "image", "rm", *tags, check=False)


if __name__ == "__main__":
    main()
