terraform {
  required_version = ">= 1.7.0, < 2.0.0"
  required_providers {
    local = {
      source  = "hashicorp/local"
      version = "~> 2.5"
    }
  }
}

# The module owns the input schema. Pass the catalog through without coercion.
variable "catalog" {
  description = "Environment -> service -> { host, port, enabled? }."
  type        = any
  nullable    = false
  default = {
    lab = {
      checkout = { host = "demo", port = 8000 }
      worker   = { host = "worker", port = 9100, enabled = false }
    }
  }
}

module "discovery" {
  source  = "./modules/discovery"
  catalog = var.catalog
}

resource "local_file" "targets" {
  filename             = "${path.root}/generated/targets.json"
  content              = "${jsonencode(module.discovery.groups)}\n"
  directory_permission = "0755"
  file_permission      = "0644"
}

output "active_targets" {
  value = length(module.discovery.groups)
}
