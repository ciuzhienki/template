// TEMPLATE MANAGED
import { authenticator, stableTag } from "./sources.mjs";
import { destination } from "./targets.mjs";

const limit = 1024 * 1024;
const maxEntries = 1024;
const ttl = 10 * 60 * 1000;

function reply(status, message) {
	return new Response(message, {
		status,
		headers: { "Cache-Control": "no-store" },
	});
}

async function readBody(request) {
	if (Number(request.headers.get("content-length")) > limit) return null;
	const chunks = [];
	let size = 0;
	for await (const chunk of request.body ?? []) {
		size += chunk.byteLength;
		if (size > limit) return null;
		chunks.push(chunk);
	}
	const bytes = new Uint8Array(size);
	let offset = 0;
	for (const chunk of chunks) {
		bytes.set(chunk, offset);
		offset += chunk.length;
	}
	return bytes;
}

async function dispatch(build, send) {
	const signal = AbortSignal.timeout(6000);
	try {
		const response = await send(build(signal));
		// The response body can contain private pipeline details.
		await response.body?.cancel().catch(() => {});
		if (response.ok) return 202;
		return response.status === 429 || response.status >= 500 ? 503 : 502;
	} catch {
		return signal.aborted ? 504 : 502;
	}
}

export function createRelay(env, { send = fetch, equal } = {}) {
	const build = destination(env);
	const verify = authenticator(env, equal);
	const source = {
		SOURCE_REPO: env.SOURCE_REPO,
		SOURCE_PROVIDER: env.SOURCE_PROVIDER,
	};
	// In-memory deduplication is an optimization. The downstream workflow remains responsible for idempotency across instances and restarts.
	const completed = new Map();
	const pending = new Set();

	return async (request) => {
		const path = new URL(request.url).pathname;
		if (path === "/healthz" && request.method === "GET")
			return reply(200, "ok");
		if (path !== "/webhook") return reply(404, "not found");
		if (request.method !== "POST") return reply(405, "POST required");
		const type = request.headers.get("content-type") ?? "";
		if (!/^application\/json(?:\s*;|$)/i.test(type))
			return reply(415, "JSON required");

		let data;
		try {
			const body = await readBody(request);
			if (!body) return reply(413, "payload too large");
			if (!(await verify(request.headers, body)))
				return reply(401, "invalid signature");
			data = JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(body));
		} catch {
			return reply(400, "invalid payload");
		}

		const tag = stableTag(source, request.headers, data);
		if (
			typeof tag !== "string" ||
			tag.length > 128 ||
			!/^v?\d+\.\d+\.\d+$/.test(tag)
		)
			return reply(204);
		const now = Date.now();
		for (const [version, expires] of completed) {
			if (expires > now) break;
			completed.delete(version);
		}
		if (completed.has(tag)) return reply(204);
		if (pending.has(tag) || pending.size >= 32)
			return reply(503, "delivery in progress");

		pending.add(tag);
		try {
			const status = await dispatch(build, send);
			if (status !== 202) return reply(status, "dispatch failed");
			if (completed.size >= maxEntries)
				completed.delete(completed.keys().next().value);
			completed.set(tag, Date.now() + ttl);
			return reply(202, "dispatched");
		} finally {
			pending.delete(tag);
		}
	};
}
