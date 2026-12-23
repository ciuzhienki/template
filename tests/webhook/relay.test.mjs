import { test } from "node:test";
import assert from "node:assert/strict";
import { createHmac, randomBytes, timingSafeEqual } from "node:crypto";
import { createRelay } from "./relay.mjs";

const providers = ["github", "gitlab", "gitea", "forgejo"];
const key = randomBytes(32);
const endpoint = "https://hook.example/webhook";
const successful = () => new Response(null, { status: 204 });

function config(source = "github", target = "github") {
	return {
		SOURCE_PROVIDER: source,
		SOURCE_REPO: source === "gitlab" ? "org/team/app" : "org/app",
		WEBHOOK_SECRET:
			source === "gitlab"
				? `whsec_${key.toString("base64")}`
				: key.toString("hex"),
		TARGET_PROVIDER: target,
		TARGET_REPO: target === "gitlab" ? "ops/team/packages" : "ops/packages",
		TARGET_API: ["gitea", "forgejo"].includes(target)
			? "https://code.example/sub/api/v1/"
			: undefined,
		TARGET_TOKEN: randomBytes(32).toString("hex"),
		TARGET_WORKFLOW: target === "gitlab" ? undefined : "follow.yml",
	};
}

function release(env, tag = "v1.2.3") {
	if (env.SOURCE_PROVIDER === "gitlab") {
		return {
			object_kind: "release",
			action: "create",
			tag,
			released_at: new Date(Date.now() - 60000).toISOString(),
			project: { path_with_namespace: env.SOURCE_REPO },
		};
	}
	return {
		action: "published",
		repository: { full_name: env.SOURCE_REPO },
		release: { tag_name: tag, draft: false, prerelease: false },
	};
}

function delivery(
	env,
	payload = release(env),
	{ timestamp = Math.floor(Date.now() / 1000), raw } = {},
) {
	const body = raw ?? JSON.stringify(payload);
	const provider = env.SOURCE_PROVIDER;
	const headers = new Headers({
		"Content-Type": "application/json; charset=utf-8",
	});
	if (provider === "gitlab") {
		headers.set("X-Gitlab-Event", "Release Hook");
		if (env.GITLAB_AUTH === "token") {
			headers.set("X-Gitlab-Token", env.WEBHOOK_SECRET);
		} else {
			const id = randomBytes(16).toString("hex");
			const signature = createHmac("sha256", key)
				.update(`${id}.${timestamp}.`)
				.update(body)
				.digest("base64");
			headers.set("webhook-id", id);
			headers.set("webhook-timestamp", String(timestamp));
			headers.set("webhook-signature", `v1,invalid v1,${signature}`);
		}
	} else {
		headers.set(`X-${provider}-Event`, "release");
		const hex = createHmac("sha256", env.WEBHOOK_SECRET)
			.update(body)
			.digest("hex");
		if (provider === "github")
			headers.set("X-Hub-Signature-256", `sha256=${hex}`);
		else headers.set(`X-${provider}-Signature`, hex);
	}
	return new Request(endpoint, { method: "POST", headers, body });
}

for (const source of providers) {
	for (const target of providers) {
		test(`${source} to ${target} dispatches only the configured workflow and ref`, async () => {
			const env = config(source, target);
			const requests = [];
			const handle = createRelay(env, {
				send: (req) => {
					requests.push(req);
					return new Response("private details", { status: 201 });
				},
			});
			const res = await handle(
				delivery(env, {
					...release(env),
					ref: "topic",
					url: "https://untrusted.example",
					inputs: { value: "上游" },
				}),
			);
			assert.equal(res.status, 202);
			assert.equal(await res.text(), "dispatched");
			assert.equal(requests.length, 1);
			const [req] = requests;
			assert.equal(req.redirect, "manual");
			assert.equal(req.method, "POST");
			assert.equal(req.headers.has("X-Gitlab-Token"), false);
			assert.equal(req.headers.has("X-Hub-Signature-256"), false);
			if (target === "gitlab") {
				assert.equal(
					req.url,
					"https://gitlab.com/api/v4/projects/ops%2Fteam%2Fpackages/trigger/pipeline",
				);
				assert.equal(req.headers.has("Authorization"), false);
				const form = new URLSearchParams(await req.text());
				assert.deepEqual(
					[...form.entries()],
					[
						["token", env.TARGET_TOKEN],
						["ref", "main"],
					],
				);
			} else {
				const base =
					target === "github"
						? "https://api.github.com"
						: "https://code.example/sub/api/v1";
				assert.equal(
					req.url,
					`${base}/repos/ops/packages/actions/workflows/follow.yml/dispatches`,
				);
				const scheme = target === "github" ? "Bearer" : "token";
				assert.equal(
					req.headers.get("Authorization"),
					`${scheme} ${env.TARGET_TOKEN}`,
				);
				assert.deepEqual(await req.json(), { ref: "main" });
			}
		});
	}

	test(`${source} rejects tampering and ignores unrelated releases`, async () => {
		const env = config(source);
		let sends = 0;
		const handle = createRelay(env, {
			send: () => {
				sends++;
				return successful();
			},
		});
		const valid = delivery(env);
		const altered = new Request(endpoint, {
			method: "POST",
			headers: valid.headers,
			body: `${await valid.text()} `,
		});
		assert.equal((await handle(altered)).status, 401);
		const wrong = delivery(env);
		wrong.headers.set(`X-${source}-Event`, "push");
		assert.equal((await handle(wrong)).status, 204);
		const other = { ...env, SOURCE_REPO: "another/owner" };
		assert.equal((await handle(delivery(other))).status, 204);
		assert.equal(
			(await handle(delivery(env, { ...release(env), action: "deleted" })))
				.status,
			204,
		);
		for (const tag of [
			"v1.0",
			"nightly",
			"v1.0.0-rc.1",
			"v1.2.3\n",
			["v1.2.3"],
			null,
			`${"1".repeat(140)}.0.0`,
		]) {
			assert.equal(
				(await handle(delivery(env, release(env, tag)))).status,
				204,
			);
		}
		assert.equal(sends, 0);
	});
}

test("provider credentials cannot be swapped and invalid signatures fail closed", async () => {
	const env = config();
	const handle = createRelay(env, { send: successful });
	for (const value of [
		"",
		"sha1=bad",
		"sha256=xx",
		`sha256=${"0".repeat(64)}`,
	]) {
		const req = delivery(env);
		req.headers.set("X-Hub-Signature-256", value);
		req.headers.set("X-Gitlab-Token", env.WEBHOOK_SECRET);
		assert.equal((await handle(req)).status, 401);
	}
	assert.equal((await handle(delivery(config("gitea")))).status, 401);
});

test("GitLab verifies the delivery id, signed timestamp and release time", async () => {
	const env = config("gitlab");
	const handle = createRelay(env, { send: successful });
	for (const offset of [-600, 600]) {
		const timestamp = Math.floor(Date.now() / 1000) + offset;
		assert.equal(
			(await handle(delivery(env, undefined, { timestamp }))).status,
			401,
		);
	}
	for (const name of ["webhook-id", "webhook-timestamp", "webhook-signature"]) {
		const req = delivery(env);
		req.headers.set(name, "invalid");
		req.headers.set("X-Gitlab-Token", env.WEBHOOK_SECRET);
		assert.equal((await handle(req)).status, 401);
	}
	for (const change of [
		{ action: "update" },
		{ object_kind: "push" },
		{ released_at: "invalid" },
		{ released_at: new Date(Date.now() + 60000).toISOString() },
	]) {
		assert.equal(
			(await handle(delivery(env, { ...release(env), ...change }))).status,
			204,
		);
	}
	assert.equal(
		(await handle(delivery(env, release(env, "1.2.3")))).status,
		202,
	);
});

test("GitLab legacy tokens need explicit configuration", async () => {
	const env = {
		...config("gitlab"),
		WEBHOOK_SECRET: key.toString("hex"),
		GITLAB_AUTH: "token",
	};
	const handle = createRelay(env, { send: successful, equal: timingSafeEqual });
	for (const value of ["", "0".repeat(env.WEBHOOK_SECRET.length)]) {
		const req = delivery(env);
		req.headers.set("X-Gitlab-Token", value);
		assert.equal((await handle(req)).status, 401);
	}
	assert.equal((await handle(delivery(env))).status, 202);
});

test("Forgejo accepts Gitea compatibility headers", async () => {
	const handle = createRelay(config("forgejo"), { send: successful });
	assert.equal((await handle(delivery(config("gitea")))).status, 202);
});

test("drafts, prereleases, incomplete releases, edits and pings never dispatch", async () => {
	for (const provider of ["github", "forgejo", "gitea"]) {
		const env = config(provider);
		const handle = createRelay(env, { send: successful });
		const event = release(env);
		for (const payload of [
			null,
			{},
			{ ...event, action: "edited" },
			{ ...event, release: { tag_name: "v1.0.0" } },
			{ ...event, release: { ...event.release, draft: true } },
			{ ...event, release: { ...event.release, prerelease: true } },
		]) {
			assert.equal((await handle(delivery(env, payload))).status, 204);
		}
		const ping = delivery(env);
		ping.headers.set(`X-${provider}-Event`, "ping");
		assert.equal((await handle(ping)).status, 204);
		const res = await handle(delivery(env, { ...event, action: "released" }));
		assert.equal(res.status, provider === "github" ? 202 : 204);
	}
});

test("enforces routing, content type, byte limit and strict JSON", async () => {
	const env = config();
	const handle = createRelay(env, { send: successful });
	assert.equal(
		(await handle(new Request("https://hook.example/healthz"))).status,
		200,
	);
	assert.equal(
		(await handle(new Request("https://hook.example/"))).status,
		404,
	);
	assert.equal((await handle(new Request(endpoint))).status, 405);
	assert.equal(
		(await handle(new Request(endpoint, { method: "POST" }))).status,
		415,
	);
	for (const raw of ["{", new Uint8Array([34, 255, 34])]) {
		assert.equal((await handle(delivery(env, undefined, { raw }))).status, 400);
	}
	const req = delivery(env);
	req.headers.set("content-length", "1048577");
	assert.equal((await handle(req)).status, 413);
	const large = delivery(env, undefined, { raw: " ".repeat(1048577) });
	assert.equal((await handle(large)).status, 413);
});

test("failures stay retryable, successful notifications are deduplicated by tag", async () => {
	const env = config();
	const responses = [307, 401, 429, 500, 0, 204, 204];
	const handle = createRelay(env, {
		send: () => {
			const status = responses.shift();
			if (!status) throw new Error("internal error");
			return new Response(status === 204 ? null : "not for the sender", {
				status,
			});
		},
	});
	for (const status of [502, 502, 503, 503, 502]) {
		const res = await handle(delivery(env));
		assert.equal(res.status, status);
		assert.equal(await res.text(), "dispatch failed");
	}
	assert.equal((await handle(delivery(env))).status, 202);
	assert.equal((await handle(delivery(env))).status, 204);
	assert.equal(
		(await handle(delivery(env, release(env, "v1.2.4")))).status,
		202,
	);
	assert.equal(responses.length, 0);
});

test("overlapping deliveries cannot acknowledge a failed dispatch", async () => {
	const env = config();
	const started = Promise.withResolvers();
	const pending = Promise.withResolvers();
	const handle = createRelay(env, {
		send: () => {
			started.resolve();
			return pending.promise;
		},
	});
	const first = handle(delivery(env));
	await started.promise;
	assert.equal((await handle(delivery(env))).status, 503);
	pending.resolve(new Response(null, { status: 503 }));
	assert.equal((await first).status, 503);
});

test("invalid deployment settings fail at startup", () => {
	const env = config();
	for (const changes of [
		{ SOURCE_PROVIDER: "other" },
		{ SOURCE_REPO: "org" },
		{ WEBHOOK_SECRET: "short" },
		{ TARGET_PROVIDER: "other" },
		{ TARGET_REPO: "ops/.." },
		{ TARGET_REPO: "ops/packages?query" },
		{ TARGET_WORKFLOW: "../ci.yml" },
		{ TARGET_REF: "" },
		{ TARGET_TOKEN: env.WEBHOOK_SECRET },
		{ TARGET_TOKEN: "" },
		{ TARGET_API: "http://api.example" },
		{ TARGET_API: "https://user@api.example" },
		{ TARGET_API: "https://api.example/?query" },
		{ TARGET_PROVIDER: "gitea" },
		{ SOURCE_PROVIDER: "gitlab" },
		{ ...config("gitlab"), GITLAB_AUTH: "token" },
	])
		assert.throws(() => createRelay({ ...env, ...changes }));
});

test("a tag becomes eligible again when the ten minute cache expires", async (t) => {
	const env = config();
	let now = Date.now();
	t.mock.method(Date, "now", () => now);
	const handle = createRelay(env, { send: successful });
	assert.equal((await handle(delivery(env))).status, 202);
	now += 599999;
	assert.equal((await handle(delivery(env))).status, 204);
	now += 1;
	assert.equal((await handle(delivery(env))).status, 202);
});

test("a timeout returns 504 without caching the tag", async (t) => {
	const env = config();
	let delay;
	const timeout = t.mock.method(AbortSignal, "timeout", (ms) => {
		delay = ms;
		return AbortSignal.abort();
	});
	const handle = createRelay(env, {
		send: (req) => {
			req.signal.throwIfAborted();
			return successful();
		},
	});
	assert.equal((await handle(delivery(env))).status, 504);
	assert.equal(delay, 6000);
	timeout.mock.restore();
	assert.equal((await handle(delivery(env))).status, 202);
});
