# Terraform service discovery for Prometheus

A manual edit can silently remove a service from monitoring. This lab turns a
service catalog into a [Prometheus discovery file](https://prometheus.io/docs/guides/file-sd/)
and demonstrates how to detect and repair that edit.

![Terraform plan returns 0 after apply, 2 after removing the target by hand and 0 after repair.](drift.svg)

The [default catalog](main.tf) has one active checkout service and one disabled
worker. The output file `generated/targets.json` contains exactly one group.

```json
[{"labels":{"environment":"lab","service":"checkout"},"targets":["demo:8000"]}]
```

## Run from the repository root

Use Terraform 1.7+ (1.x). The first initialization downloads the locked
`hashicorp/local` provider. The lab runs without a cloud account.

```sh
cd terraform-discovery
terraform init
terraform fmt -check -recursive
terraform validate
terraform test
terraform apply
terraform plan -detailed-exitcode
```

Review the plan before confirming each apply. Expect one local file and
`active_targets = 1`. The next plan should return **0** (no changes).

### Run Terraform in a container

The [Compose service](compose.yaml) mounts this directory at `/work`. From
`terraform-discovery/`, run these commands instead of the host CLI.

```sh
docker compose run --rm terraform init -lockfile=readonly
docker compose run --rm terraform test
docker compose run --rm terraform apply
docker compose run --rm terraform plan -detailed-exitcode
```

The lock file includes Linux and Windows amd64 provider checksums.
Use one Terraform process at a time. Both methods share the same state file.
See the [container drill](../prometheus-grafana/evidence/docker.md) for the
live discovery test, alert recovery and cleanup.

## Drift recovery

Use the disposable lab output only. In Bash, simulate an accidental edit with
`printf '[]\n' > generated/targets.json`. In PowerShell, use
`Set-Content -LiteralPath generated/targets.json -Value '[]' -Encoding ascii`.

| Action | Expected evidence |
| --- | --- |
| `terraform plan -detailed-exitcode` | Exit **2**, one file to create |
| `terraform apply` | The checkout group is restored |
| `terraform plan -detailed-exitcode` | Exit **0**, no changes |
| `terraform destroy` | One file removed |

Inspect the exit status immediately with `echo $?` in Bash or `$LASTEXITCODE`
in PowerShell. Exit **1** means an error. The provider treats a content
mismatch as a missing managed file, which explains the create action.

## Catalog contract

The [discovery module](modules/discovery/main.tf) accepts a map of environments.
Each environment maps service names to a host, integer port and optional
`enabled` flag. For a different catalog, create a local `terraform.tfvars`
with the following content. This replaces the entire default catalog.

```hcl
catalog = {
  lab   = { checkout = { host = "demo", port = 8000 } }
  stage = { checkout = { host = "stage.example", port = 8000 } }
}
```

Map keys become stable labels. Terraform iterates keys in lexical order, so
reordering entries leaves the JSON unchanged. Disabled entries are validated
before filtering. An entirely disabled catalog renders `[]`.

## Connect to Prometheus

The [companion monitoring lab](../prometheus-grafana/#use-terraform-discovery)
can read this file directly. Its Compose network resolves the default
`demo:8000` target. Mount the directory read-only so a replacement file
is visible to the running Prometheus process. Use the default catalog
for this exercise. The example `stage.example` above is a placeholder.

```yaml
scrape_configs:
  - job_name: checkout
    file_sd_configs:
      - files: ["/etc/prometheus/discovery/targets.json"]
```

## Verification and limits

Tested with Terraform 1.12.2 and `hashicorp/local` 2.9.1 on Windows and in Linux containers.
All [seven plan tests](tests/catalog.tftest.hcl) passed, including four
expected rejections. The drift drill returned **0 → 2 → 0** and the restored
file matched its original SHA-256 digest.

This AI-assisted learning lab manages one local file. It uses local state,
assumes a single writer and checks hostname syntax only. Drift detection
runs on demand. Prometheus runs separately.
