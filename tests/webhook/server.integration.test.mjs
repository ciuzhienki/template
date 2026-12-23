import assert from "node:assert/strict";
import { once } from "node:events";
import { createHmac, randomBytes } from "node:crypto";
import { test } from "node:test";
import { parseEnv } from "node:util";
import { readFileSync } from "node:fs";
import { webhookServer } from "./server.mjs";
import worker from "./worker.mjs";

function config() {
	return {
		...parseEnv(
			readFileSync(new URL("./.env.example", import.meta.url), "utf8"),
		),
		WEBHOOK_SECRET: randomBytes(32).toString("hex"),
		TARGET_TOKEN: randomBytes(24).toString("hex"),
	};
}

function event(env) {
	const body = JSON.stringify({
		action: "published",
		repository: { full_name: env.SOURCE_REPO },
		release: {
			tag_name: "v1.2.3",
			draft: false,
			prerelease: false,
			name: "新版本",
		},
	});
	const mac = createHmac("sha256", env.WEBHOOK_SECRET)
		.update(body)
		.digest("hex");
	return {
		body,
		method: "POST",
		headers: {
			"X-GitHub-Event": "release",
			"Content-Type": "application/json",
			"X-Hub-Signature-256": `sha256=${mac}`,
		},
	};
}

test("Node serves real HTTP requests and dispatches the configured repository once", async (t) => {
	const env = config();
	const requests = [];
	const server = webhookServer(env, (req) => {
		requests.push(req);
		return new Response(null, { status: 204 });
	});
	server.listen(0, "127.0.0.1");
	t.after(() => server.close());
	await once(server, "listening");
	const root = `http://127.0.0.1:${server.address().port}`;
	const hook = `${root}/webhook`;
	const health = await fetch(`${root}/healthz`);
	assert.equal(health.status, 200);
	assert.equal(await health.text(), "ok");
	const invalid = event(env);
	invalid.body += "\n";
	assert.equal((await fetch(hook, invalid)).status, 401);
	const large = event(env);
	large.body = "0".repeat(1048577);
	assert.equal((await fetch(hook, large)).status, 413);
	assert.equal((await fetch(hook, event(env))).status, 202);
	assert.equal((await fetch(hook, event(env))).status, 204);
	assert.equal(requests.length, 1);
	const [request] = requests;
	assert.equal(
		request.url,
		`https://api.github.com/repos/${env.TARGET_REPO}/actions/workflows/update.yml/dispatches`,
	);
	assert.deepEqual(await request.json(), { ref: "main" });
});

test("Worker uses only its bindings, and reports incomplete settings without details", async (t) => {
	const env = config();
	const send = t.mock.method(
		globalThis,
		"fetch",
		() => new Response(null, { status: 204 }),
	);
	const hook = "https://hook.example/webhook";
	const handle = (bindings) =>
		worker.fetch(new Request(hook, event(env)), bindings);
	const missing = await handle({ ...env, TARGET_TOKEN: undefined });
	assert.equal(missing.status, 503);
	assert.equal(await missing.text(), "invalid relay configuration");
	assert.equal((await handle(env)).status, 202);
	assert.equal((await handle(env)).status, 204);
	const other = { ...env, TARGET_REF: "packaging/release" };
	assert.equal((await handle(other)).status, 202);
	assert.equal(send.mock.callCount(), 2);
	const [request] = send.mock.calls[1].arguments;
	assert.deepEqual(await request.json(), { ref: "packaging/release" });
});
