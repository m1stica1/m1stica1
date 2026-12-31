"""Read the tested revision, its jobs and small, named JSON artifacts."""
import hashlib
import io
import json
import os
from pathlib import Path
import re
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lab_markdown
import metrics
from results import (
    ANSIBLE, KUBE, LABS, NETWORK, OWNER, RELEASE, SNAPSHOT, TERRAFORM,
    positive, update, validate,
)


def download(url, *, authenticated=False, limit=1_000_000):
    request = Request(url, headers={"User-Agent": "pinned-lab-results"})
    if authenticated:
        # Keep the repository token off temporary storage redirects.
        request.add_unredirected_header("Authorization", "Bearer " + os.environ["GH_TOKEN"])
    for retry in range(4):
        try:
            with urlopen(request, timeout=30) as response:
                data = response.read(limit + 1)
            if len(data) > limit:
                raise ValueError("Unexpected response size")
            return data
        except (URLError, TimeoutError) as exc:
            if retry == 3 or (isinstance(exc, HTTPError) and exc.code not in (404, 429, 500, 502, 503, 504)):
                raise
            time.sleep(2 ** (retry + 1))


def api(repo, path, *, binary=False):
    if repo not in LABS:
        raise ValueError("Unknown lab")
    url = f"https://api.github.com/repos/{OWNER}/{repo}/{path}"
    data = download(url, authenticated=True, limit=12_000_000)
    return data if binary else json.loads(data)


def eligible(repo, run):
    return (
        run["status"] == "completed" and run["conclusion"] == "success"
        and run["head_branch"] == "main" and run["event"] in ("push", "workflow_dispatch")
        and (run.get("head_repository") or {}).get("full_name") == f"{OWNER}/{repo}"
        and run.get("path") == ".github/workflows/" + LABS[repo][1]
    )


def latest(repo):
    workflow = LABS[repo][1]
    response = api(repo, f"actions/workflows/{workflow}/runs?branch=main&status=success&per_page=50")
    runs = response["workflow_runs"]
    # Also handle a just-completed run before the list endpoint has indexed it.
    if os.environ.get("GITHUB_EVENT_NAME") == "workflow_run":
        event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes())
        run_id = event["workflow_run"]["id"]
        if not positive(run_id):
            raise ValueError("Invalid run ID")
        runs.append(api(repo, f"actions/runs/{run_id}"))
    candidates = [r for r in runs if eligible(repo, r)]
    if not candidates:
        raise ValueError(f"No successful main run for {workflow}")
    return max(candidates, key=lambda x: (x["run_number"], x["run_attempt"]))


def unpack_drill(data, digest):
    if "sha256:" + hashlib.sha256(data).hexdigest() != digest:
        raise ValueError("Unexpected artifact digest")
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        files = [f for f in archive.infolist() if f.filename in ("drill.json", ".run/drill.json")]
        if len(files) != 1 or files[0].file_size > 256_000:
            raise ValueError("Expected one small drill.json")
        return json.loads(archive.read(files[0]))


def report_for(repo, run):
    name = {NETWORK: "failover-report", TERRAFORM: "dev-drill"}.get(repo)
    if not name:
        return None
    entries = api(repo, f"actions/runs/{run['id']}/artifacts?name={name}")["artifacts"]
    matches = [a for a in entries if a["name"] == name and not a["expired"]]
    if len(matches) != 1 or not positive(matches[0]["id"]):
        raise ValueError(f"Expected a current {name} artifact")
    item = matches[0]
    data = api(repo, f"actions/artifacts/{item['id']}/zip", binary=True)
    return unpack_drill(data, item["digest"])


def runtimes(repo, run, logs):
    # Read the workflow at the tested SHA, not at a moving branch.
    path = run["path"]
    raw = f"https://raw.githubusercontent.com/{OWNER}/{repo}/{run['head_sha']}/{path}"
    workflow = download(raw).decode()
    names = ["checkout", "setup-python"] if repo == KUBE else ["checkout"]
    versions = {}
    uses_node24 = True
    for name in names:
        ref, version = re.findall(
            rf"uses:\s+actions/{name}@([a-f0-9]{{40}})\s+#\s*v(\d+\.\d+\.\d+)", workflow
        )[0]
        if f"actions/{name}@{ref}" not in logs:
            raise ValueError(f"Could not confirm {name} in the job log")
        manifest = download(f"https://raw.githubusercontent.com/actions/{name}/{ref}/action.yml")
        uses_node24 &= bool(re.search(rb"""(?m)^\s*using:\s*['"]?node24['"]?\s*$""", manifest))
        versions[name] = version
    warning = bool(re.search(r"(?i)##\[warning\].*node(?:\.js)?\s*20", logs))
    return dict(actions=versions, node24=uses_node24, node20_warning=warning)


def collect(repo, run):
    if not eligible(repo, run) or not positive(run["id"]):
        raise ValueError("Ineligible workflow")
    jobs = api(repo, f"actions/runs/{run['id']}/jobs?per_page=100")
    expected = set(metrics.JOBS[repo])
    if (jobs["total_count"] != len(expected)
            or {j["name"] for j in jobs["jobs"]} != expected
            or any(j["run_id"] != run["id"] or j["conclusion"] != "success"
                   or not positive(j["id"]) for j in jobs["jobs"])):
        raise ValueError("Missing or unsuccessful job")
    ids = {j["name"]: j["id"] for j in jobs["jobs"]}
    logs = {
        name: api(repo, f"actions/jobs/{jid}/logs", binary=True).decode("utf-8-sig", "replace")
        for name, jid in ids.items()
    }
    data = dict(
        schema=1, repo=repo, workflow=LABS[repo][1], run=run["id"], number=run["run_number"],
        attempt=run["run_attempt"], sha=run["head_sha"], date=run["updated_at"][:10],
        jobs=ids, metrics=metrics.collect(repo, logs, report_for(repo, run)),
    )
    if repo in (KUBE, RELEASE, ANSIBLE):
        data.update(runtimes(repo, run, "\n".join(logs.values())))
    return validate(repo, data)


def current_result(repo, run, previous):
    if previous:
        validate(repo, previous)
        if (previous["number"], previous["attempt"]) > (run["run_number"], run["run_attempt"]):
            raise ValueError("Refusing to replace a newer result")
        if (previous["run"], previous["attempt"]) == (run["id"], run["run_attempt"]):
            return previous
    return collect(repo, run)


def main():
    owner, repo = os.environ["GITHUB_REPOSITORY"].split("/")
    if owner != OWNER or repo not in LABS:
        raise ValueError("Unexpected repository")
    readme = Path("README.md")
    snapshot = Path(SNAPSHOT)
    previous = json.loads(snapshot.read_bytes()) if snapshot.exists() else None
    data = current_result(repo, latest(repo), previous)
    body = update(readme.read_bytes().decode(), "results", lab_markdown.render(data))
    readme.write_bytes(body.encode())
    snapshot.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"Verified {repo} run #{data['number']} at {data['sha']}")


if __name__ == "__main__":
    main()
