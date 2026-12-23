# Plans alone, which reach no account, so a placeholder stands for the token.
provider "cloudflare" {
  api_token = "0000000000000000000000000000000000000000"
}

variables {
  account_id     = "0123456789abcdef0123456789abcdef"
  name           = "demo-webhook"
  settings       = { SOURCE_PROVIDER = "github" }
  target_token   = "the token of the target"
  webhook_secret = "a secret of 16 characters or more"
}

run "uploads_what_the_relay_needs" {
  command = plan

  assert {
    condition = toset(cloudflare_worker_version.relay.modules[*].name) == toset(concat(
      [cloudflare_worker_version.relay.main_module],
      flatten([for module in cloudflare_worker_version.relay.modules : regexall("from \"\\./([^\"]+)\"", file(module.content_file))]),
    ))
    error_message = "The Worker needs the modules that its own import, and no other."
  }

  assert {
    condition     = { for binding in cloudflare_worker_version.relay.bindings : binding.name => binding.type } == { SOURCE_PROVIDER = "plain_text", TARGET_TOKEN = "secret_text", WEBHOOK_SECRET = "secret_text" }
    error_message = "The Worker gets the settings as they are, and both secrets as secrets."
  }
}

run "refuses_a_short_secret" {
  command = plan

  variables {
    webhook_secret = "short"
  }

  expect_failures = [var.webhook_secret]
}
