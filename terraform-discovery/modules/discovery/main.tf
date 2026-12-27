variable "catalog" {
  description = "Services keyed by environment and service name."
  nullable    = false
  type = map(map(object({
    host    = string
    port    = number
    enabled = optional(bool, true)
  })))

  validation {
    condition = try(alltrue([
      for env, services in var.catalog :
      can(regex("^[a-z][a-z0-9-]{0,62}$", env)) &&
      alltrue([for name in keys(services) : can(regex("^[a-z][a-z0-9-]{0,62}$", name))])
    ]), false)
    error_message = "Use 1-63 lowercase letters, digits or hyphens for names, starting with a letter."
  }

  validation {
    condition = try(alltrue(flatten([
      for services in var.catalog : [
        for svc in services :
        length(svc.host) <= 253 && alltrue([
          for part in split(".", svc.host) :
          can(regex("^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$", part))
        ])
      ]
    ])), false)
    error_message = "Use lowercase DNS host names without a scheme, port or path."
  }

  validation {
    condition = try(alltrue(flatten([
      for services in var.catalog : [
        for svc in services :
        svc.port >= 1 && svc.port <= 65535 && floor(svc.port) == svc.port
      ]
    ])), false)
    error_message = "Each port must be an integer from 1 to 65535."
  }
}

output "groups" {
  description = "One Prometheus target group per enabled service, sorted by map keys."
  value = flatten([
    for env, services in var.catalog : [
      for name, svc in services : {
        labels  = { environment = env, service = name }
        targets = ["${svc.host}:${svc.port}"]
      } if svc.enabled
    ]
  ])
}
