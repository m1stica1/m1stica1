run "default_file_contract" {
  command = plan

  assert {
    condition = local_file.targets.filename == "./generated/targets.json" && jsondecode(local_file.targets.content) == [{
      labels  = { environment = "lab", service = "checkout" }
      targets = ["demo:8000"]
    }]
    error_message = "The monitoring lab expects only checkout on demo:8000."
  }
}

run "ordered_groups_with_distinct_labels" {
  command = plan
  variables {
    catalog = {
      stage = { api = { host = "stage.example", port = 443 } }
      lab = {
        zulu = { host = "worker-1", port = 65535 }
        api  = { host = "demo", port = 1 }
      }
    }
  }
  assert {
    condition = [for group in jsondecode(local_file.targets.content) :
      "${group.labels.environment}/${group.labels.service}=${one(group.targets)}"
    ] == ["lab/api=demo:1", "lab/zulu=worker-1:65535", "stage/api=stage.example:443"]
    error_message = "Preserve labels and order by environment, then service."
  }
}

run "all_disabled" {
  command = plan
  variables {
    catalog = { lab = { api = { host = "demo", port = 8000, enabled = false } } }
  }
  assert {
    condition     = output.active_targets == 0 && jsondecode(local_file.targets.content) == []
    error_message = "A disabled catalog must produce an empty JSON array."
  }
}

run "reject_url" {
  command = plan
  module { source = "./modules/discovery" }
  variables {
    catalog = { lab = { api = { host = "http://demo/metrics", port = 8000 } } }
  }
  expect_failures = [var.catalog]
}

run "reject_invalid_environment" {
  command = plan
  module { source = "./modules/discovery" }
  variables {
    catalog = { "Dev Cluster" = { api = { host = "demo", port = 8000 } } }
  }
  expect_failures = [var.catalog]
}

run "reject_fractional_port" {
  command = plan
  module { source = "./modules/discovery" }
  variables {
    catalog = { lab = { api = { host = "demo", port = 80.5 } } }
  }
  expect_failures = [var.catalog]
}

run "validate_even_disabled_entries" {
  command = plan
  module { source = "./modules/discovery" }
  variables {
    catalog = { lab = { api = { host = "demo", port = 65536, enabled = false } } }
  }
  expect_failures = [var.catalog]
}
