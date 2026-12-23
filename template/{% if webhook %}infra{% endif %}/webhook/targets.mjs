// TEMPLATE MANAGED
// Build a fixed request from deployment settings alone. The upstream event supplies no URL, ref, workflow name, or inputs.
const providers = new Set(["github", "gitlab", "gitea", "forgejo"]);

function checkRepo(provider, name) {
	if (!providers.has(provider) || typeof name !== "string") return false;
	const parts = name.split("/");
	return (
		parts.length >= 2 &&
		(provider === "gitlab" || parts.length === 2) &&
		parts.every((p) => /^[\w.-]+$/.test(p) && p !== "." && p !== "..")
	);
}

function apiBase(env) {
	const base =
		env.TARGET_API ??
		{ github: "https://api.github.com", gitlab: "https://gitlab.com/api/v4" }[
			env.TARGET_PROVIDER
		];
	if (!URL.canParse(base)) throw new Error("Missing or invalid TARGET_API");
	const url = new URL(base);
	if (
		url.protocol !== "https:" ||
		url.username ||
		url.password ||
		url.search ||
		url.hash
	) {
		throw new Error(
			"TARGET_API must be an HTTPS base URL without credentials, query or fragment",
		);
	}
	return url.href.replace(/\/+$/, "");
}

export function destination(env) {
	const {
		TARGET_PROVIDER: provider,
		TARGET_REPO: repo,
		TARGET_TOKEN: token,
		TARGET_WORKFLOW: workflow,
		TARGET_REF: ref = "main",
	} = env;
	if (!checkRepo(env.SOURCE_PROVIDER, env.SOURCE_REPO))
		throw new Error("Invalid SOURCE_PROVIDER or SOURCE_REPO");
	if (!checkRepo(provider, repo))
		throw new Error("Invalid TARGET_PROVIDER or TARGET_REPO");
	if (!env.WEBHOOK_SECRET || env.WEBHOOK_SECRET.length < 16)
		throw new Error("Set WEBHOOK_SECRET to at least 16 characters");
	if (!token || /\s/.test(token) || token === env.WEBHOOK_SECRET)
		throw new Error("Set a separate TARGET_TOKEN");
	if (!ref || /[\s\\]/.test(ref)) throw new Error("Invalid TARGET_REF");
	const api = apiBase(env);
	const headers = {
		"User-Agent": "release-webhook",
		Accept: "application/json",
	};
	// Neither runtime should forward credentials to a redirect target. The relay treats 3xx as a failure.
	const options = { method: "POST", redirect: "manual", headers };
	if (provider === "gitlab") {
		const url = `${api}/projects/${encodeURIComponent(repo)}/trigger/pipeline`;
		return (signal) =>
			new Request(url, {
				...options,
				signal,
				body: new URLSearchParams({ token, ref }),
			});
	}
	if (typeof workflow !== "string" || !/^[\w.-]+\.ya?ml$/.test(workflow)) {
		throw new Error("TARGET_WORKFLOW must name a YAML file");
	}
	const url = `${api}/repos/${repo}/actions/workflows/${workflow}/dispatches`;
	headers.Authorization = `${provider === "github" ? "Bearer" : "token"} ${token}`;
	headers["Content-Type"] = "application/json";
	return (signal) =>
		new Request(url, { ...options, signal, body: JSON.stringify({ ref }) });
}
