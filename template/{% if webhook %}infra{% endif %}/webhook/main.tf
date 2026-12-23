# TEMPLATE MANAGED
# The relay as a Cloudflare Worker. The provider uploads each module as it is, so there is no bundle to build. A change of the code, a setting, or a secret makes a new version, which then takes all the traffic.
terraform {
  required_version = ">= 1.8"

  required_providers {
    cloudflare = {
      source  = "cloudflare/cloudflare"
      version = "~> 5.30"
    }
  }
}

variable "account_id" {
  description = "The ID of the Cloudflare account"
  type        = string
}

variable "name" {
  description = "The name of the Worker, which its address on workers.dev starts with"
  type        = string
}

variable "settings" {
  description = "The settings of the relay under their names in docs/webhook.md, without the secrets"
  type        = map(string)
}

variable "target_token" {
  description = "The token that starts the target workflow or pipeline"
  type        = string
  sensitive   = true
}

variable "webhook_secret" {
  description = "The secret that the source host signs each delivery with"
  type        = string
  sensitive   = true

  validation {
    condition     = length(var.webhook_secret) >= 16
    error_message = "The relay takes a secret of at least 16 characters."
  }
}

resource "cloudflare_worker" "relay" {
  account_id = var.account_id
  name       = var.name

  subdomain = {
    enabled          = true
    previews_enabled = false
  }
}

resource "cloudflare_worker_version" "relay" {
  account_id         = var.account_id
  worker_id          = cloudflare_worker.relay.id
  compatibility_date = "2026-01-01"
  main_module        = "worker.mjs"

  modules = [for name in ["relay.mjs", "sources.mjs", "targets.mjs", "worker.mjs"] : {
    name         = name
    content_type = "application/javascript+module"
    content_file = "${path.module}/${name}"
  }]

  bindings = concat(
    [for name, value in var.settings : { name = name, type = "plain_text", text = value }],
    [
      { name = "TARGET_TOKEN", type = "secret_text", text = var.target_token },
      { name = "WEBHOOK_SECRET", type = "secret_text", text = var.webhook_secret },
    ],
  )
}

resource "cloudflare_workers_deployment" "relay" {
  account_id  = var.account_id
  script_name = cloudflare_worker.relay.name
  strategy    = "percentage"

  versions = [{
    percentage = 100
    version_id = cloudflare_worker_version.relay.id
  }]
}

output "url" {
  description = "The address that the webhook of the source repository sends releases to"
  value       = "${cloudflare_worker.relay.subdomain.url}/webhook"
  # A webhook made before the deployment would send its ping to a Worker without code.
  depends_on = [cloudflare_workers_deployment.relay]
}
