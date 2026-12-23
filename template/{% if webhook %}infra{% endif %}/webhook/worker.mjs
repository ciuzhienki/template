// TEMPLATE MANAGED
import { createRelay } from "./relay.mjs";

const instances = new WeakMap();

export default {
	async fetch(request, env) {
		let handle = instances.get(env);
		if (!handle) {
			try {
				handle = createRelay(env, {
					equal: (a, b) => crypto.subtle.timingSafeEqual(a, b),
				});
			} catch {
				return new Response("invalid relay configuration", { status: 503 });
			}
			instances.set(env, handle);
		}
		return handle(request);
	},
};
