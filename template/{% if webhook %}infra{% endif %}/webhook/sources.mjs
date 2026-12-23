// TEMPLATE MANAGED
// The configured provider selects exactly one authentication method. Never infer it from a request header.
const encoder = new TextEncoder();

function unbase64(value) {
	try {
		return Uint8Array.from(atob(value), (c) => c.charCodeAt(0));
	} catch {
		return null;
	}
}

function hmac(secret) {
	if (!secret || secret.length < 16) throw new Error("Invalid WEBHOOK_SECRET");
	// Workers do not permit I/O or cryptography at module initialization.
	let key;
	return async (bytes, signature) => {
		if (signature?.length !== 32) return false;
		key ??= await crypto.subtle.importKey(
			"raw",
			secret,
			{ name: "HMAC", hash: "SHA-256" },
			false,
			["verify"],
		);
		return crypto.subtle.verify("HMAC", key, signature, bytes);
	};
}

function gitlabAuth(env, equal) {
	const secret = env.WEBHOOK_SECRET;
	if (env.GITLAB_AUTH === "token") {
		if (secret.startsWith("whsec_"))
			throw new Error("Use signing mode for a GitLab signing token");
		const expected = encoder.encode(secret);
		return (headers) => {
			const supplied = encoder.encode(headers.get("x-gitlab-token") ?? "");
			return supplied.length === expected.length && equal(expected, supplied);
		};
	}
	if (
		(env.GITLAB_AUTH ?? "signing") !== "signing" ||
		!secret.startsWith("whsec_")
	) {
		throw new Error("Expected a GitLab signing token in WEBHOOK_SECRET");
	}
	const verify = hmac(unbase64(secret.slice(6)));
	return async (headers, bytes) => {
		const id = headers.get("webhook-id");
		const timestamp = headers.get("webhook-timestamp");
		if (
			!id ||
			!/^[0-9]{1,12}$/.test(timestamp) ||
			Math.abs(Date.now() / 1000 - Number(timestamp)) > 300
		) {
			return false;
		}
		const prefix = encoder.encode(`${id}.${timestamp}.`);
		const message = new Uint8Array(prefix.length + bytes.length);
		message.set(prefix);
		message.set(bytes, prefix.length);
		for (const entry of (headers.get("webhook-signature") ?? "").split(" ")) {
			if (
				entry.startsWith("v1,") &&
				(await verify(message, unbase64(entry.slice(3))))
			)
				return true;
		}
		return false;
	};
}

export function authenticator(env, equal) {
	if (env.SOURCE_PROVIDER === "gitlab") return gitlabAuth(env, equal);
	const verify = hmac(encoder.encode(env.WEBHOOK_SECRET));
	return (headers, bytes) => {
		let hex;
		switch (env.SOURCE_PROVIDER) {
			case "github":
				hex = headers
					.get("x-hub-signature-256")
					?.match(/^sha256=([a-f0-9]{64})$/)?.[1];
				break;
			case "gitea":
				hex = headers.get("x-gitea-signature");
				break;
			case "forgejo":
				hex =
					headers.get("x-forgejo-signature") ??
					headers.get("x-gitea-signature");
				break;
		}
		if (!hex || !/^[a-f0-9]{64}$/.test(hex)) return false;
		return verify(
			bytes,
			Uint8Array.from(hex.match(/../g), (pair) => parseInt(pair, 16)),
		);
	};
}

// Event headers are unsigned. Check the repository, action and release in the authenticated payload as well.
export function stableTag(
	{ SOURCE_PROVIDER: provider, SOURCE_REPO: repo },
	headers,
	data,
) {
	if (provider === "gitlab") {
		if (
			headers.get("x-gitlab-event") !== "Release Hook" ||
			data?.object_kind !== "release" ||
			data.action !== "create" ||
			data.project?.path_with_namespace !== repo ||
			!(Date.parse(data.released_at) <= Date.now())
		)
			return null;
		return data.tag;
	}
	const event =
		headers.get(`x-${provider}-event`) ??
		(provider === "forgejo" ? headers.get("x-gitea-event") : null);
	if (
		event !== "release" ||
		data?.repository?.full_name !== repo ||
		(data.action !== "published" &&
			!(provider === "github" && data.action === "released")) ||
		data.release?.draft !== false ||
		data.release.prerelease !== false
	)
		return null;
	return data.release.tag_name;
}
