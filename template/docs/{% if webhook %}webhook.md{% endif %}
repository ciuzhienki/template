# Release Webhook

<!-- TEMPLATE MANAGED -->

A release of the upstream project starts a workflow of this repository through a small relay. The upstream repository needs only a webhook, with the address of the relay and a secret, and no code, workflow, or token.

The relay checks the signature of each delivery and ignores drafts, pre-releases, and other events. It then sends a fixed request that contains nothing from the event, so the workflow looks up the release itself. The token that starts the workflow stays with the relay.

`infra/webhook/` holds the relay and the OpenTofu module that deploys it as a Cloudflare Worker, and `infra/main.tf` sets it up for this project. The relay has no dependencies, so it also runs on [Node.js or in a container](#run-without-cloudflare).

## Deploy

You need:

- The target workflow on the default branch, with Actions allowed to create pull requests.
- A Cloudflare account with a `workers.dev` subdomain, which the dashboard creates when you first open **Workers & Pages**.
- A [Cloudflare API token](https://developers.cloudflare.com/fundamentals/api/get-started/create-token/) with the permission **Workers Scripts: Edit** for that account.
- A fine-grained GitHub token for this repository alone, with [write access to Actions](https://docs.github.com/en/rest/actions/workflows#create-a-workflow-dispatch-event). It can start every workflow of the repository.
- For an upstream project on GitHub, admin access to it, and `gh` with the scope that manages webhooks: `gh auth refresh --scopes admin:repo_hook`.

Set `CLOUDFLARE_API_TOKEN` in the shell, then run:

```sh
tofu -chdir=infra init
tofu -chdir=infra apply
```

OpenTofu asks for the account ID, the GitHub token, and a passphrase of at least 16 characters that encrypts its state. To answer once, put the variables in `infra/terraform.tfvars`, which Git ignores. Commit `infra/.terraform.lock.hcl`.

For an upstream project on GitHub, this creates the webhook too, with a random secret that you never see. Its ping should show the status `204` under **Recent Deliveries**.

For another host, add the webhook there by hand, for release events in JSON, with the address that `tofu -chdir=infra output url` prints. Gitea and Forgejo take the secret that `tofu -chdir=infra output webhook_secret` prints. GitLab shows a signing token when you add the webhook, and OpenTofu asks for it, so add the webhook first. Its address is `https://<name>.<subdomain>.workers.dev/webhook`, with the name in `infra/main.tf`.

The state in `infra/terraform.tfstate` stays on your machine. If you lose it or the passphrase, delete the Worker and the webhook by hand and apply again. To share it, add a backend to `infra/main.tf`.

### Renew the Secrets

Once the GitHub token expires, deliveries show the status `502`. Apply again with a new token. To change a generated webhook secret, run `tofu -chdir=infra apply -replace=random_password.webhook`, which on GitHub changes both sides.

## Settings

The source and the target can be on different hosts. `infra/main.tf` lists these under `settings`, and the two secrets apart:

| Setting | Value |
| --- | --- |
| `SOURCE_PROVIDER`, `TARGET_PROVIDER` | `github`, `gitlab`, `gitea`, or `forgejo` |
| `SOURCE_REPO`, `TARGET_REPO` | The exact path, such as `owner/repo`, or `group/subgroup/project` on GitLab |
| `TARGET_WORKFLOW` | The file name of a workflow that takes `workflow_dispatch` without required inputs. GitLab needs none |
| `TARGET_REF` | The branch to run on, by default `main` |
| `TARGET_API` | The base of the API over HTTPS, such as `https://code.example.org/api/v1`. GitHub and GitLab have a default |
| `WEBHOOK_SECRET` | At least 16 characters, different for each source |
| `TARGET_TOKEN` | A token that may start the target. For GitLab, a [pipeline trigger token](https://docs.gitlab.com/ci/triggers/) |

| Source | Signature and Events |
| --- | --- |
| [`github`](https://docs.github.com/en/webhooks/using-webhooks/validating-webhook-deliveries) | HMAC-SHA256 in `X-Hub-Signature-256`, for `published` and `released` |
| [`gitlab`](https://docs.gitlab.com/user/project/integrations/webhooks/#signing-tokens) | A signing token that starts with `whsec_`, for a release whose `released_at` has arrived. The clocks may differ by five minutes |
| [`gitea`](https://docs.gitea.com/usage/repository/webhooks/) | HMAC-SHA256 in `X-Gitea-Signature`, for `published` |
| [`forgejo`](https://forgejo.org/docs/latest/user/repository/webhooks/) | HMAC-SHA256 in `X-Forgejo-Signature` or `X-Gitea-Signature`, for `published` |

An older GitLab has no signing tokens. Set `GITLAB_AUTH` to `token` there, and the relay compares the secret token of the webhook instead, which signs neither the body nor the time.

Only tags such as `v1.2.3` or `1.2.3` start the target.

## Run without Cloudflare

`infra/webhook/server.mjs` runs the same relay on Node.js 24 LTS or later. In that directory, copy `.env.example` to `.env`, fill in the settings of `infra/main.tf` and the two secrets, and run one of these:

```sh
node --env-file=.env server.mjs
```

```sh
docker build -t release-webhook .
docker run --rm --env-file .env -p 127.0.0.1:8787:8787 release-webhook
```

Both listen on `127.0.0.1:8787`. `HOST` and `PORT` change the address of the first one. Put a reverse proxy with HTTPS in front that keeps the body and the headers as they are, and logs neither.

## Find a Failure

The source host lists each delivery with the status that the relay returned:

| Status | Meaning |
| --- | --- |
| `202` | The target accepted the request. Its own run shows the rest |
| `204` | The event needs no run, or its tag started one in the last ten minutes |
| `400`, `401`, `413`, `415` | The body is not JSON, the secret differs, or the body is over 1 MiB |
| `502` | The target refused the request, as with an expired token |
| `503`, `504` | The settings are incomplete, the target is down or slow, or another delivery of the tag is on its way |

`GET /healthz` returns `200` while the relay runs with complete settings. It does not reach the target.

Each instance keeps the last tags in memory, so a tag can start the target twice. The workflows of this project handle that. To repeat a missed event, [redeliver it](https://docs.github.com/en/webhooks/testing-and-troubleshooting-webhooks/redelivering-webhooks) or start the workflow by hand. The daily Update workflow also finds the release.
