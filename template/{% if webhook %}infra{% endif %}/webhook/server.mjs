// TEMPLATE MANAGED
// The relay on Node.js, for a server or a container.
//
// usage: node --env-file=.env server.mjs
import { timingSafeEqual } from "node:crypto";
import { createServer } from "node:http";
import { createRelay } from "./relay.mjs";

export function webhookServer(env, send) {
	const handle = createRelay(env, { equal: timingSafeEqual, send });
	return createServer(
		{ headersTimeout: 10000, requestTimeout: 15000 },
		async (req, res) => {
			try {
				const response = await handle({
					url: `http://localhost${req.url}`,
					method: req.method,
					headers: new Headers(req.headers),
					body: req.iterator({ destroyOnReturn: false }),
				});
				if (!req.complete) res.setHeader("Connection", "close");
				res.writeHead(response.status, Object.fromEntries(response.headers));
				res.end(await response.text());
				if (response.status === 202 || response.status >= 500) {
					console.info(
						`${new Date().toISOString()} ${response.ok ? "I" : "E"} webhook: HTTP ${response.status}`,
					);
				}
			} catch {
				res.writeHead(400).end();
			}
		},
	);
}

if (import.meta.main) {
	if (process.argv.length > 2) {
		console.error("usage: node --env-file=.env server.mjs");
		process.exit(1);
	}
	const port = Number(process.env.PORT ?? 8787);
	if (!Number.isInteger(port) || port < 1 || port > 65535)
		throw new Error("Invalid PORT");
	const host = process.env.HOST || "127.0.0.1";
	const server = webhookServer(process.env);
	server.listen(port, host, () => {
		console.info(
			`${new Date().toISOString()} I webhook: listening on ${host}:${port}`,
		);
	});
	for (const signal of ["SIGINT", "SIGTERM"]) {
		process.once(signal, () => server.close());
	}
}
