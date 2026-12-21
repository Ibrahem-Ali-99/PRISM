import { ApiError } from "@/lib/api";
import { loadShowcaseSnapshot, showcaseKey } from "./loader";

export async function showcaseRequest<T>(path: string, init?: RequestInit): Promise<T> {
  const snapshot = await loadShowcaseSnapshot();
  const method = (init?.method ?? "GET").toUpperCase();
  const key = showcaseKey(method, path);
  let entry = snapshot.responses[key];

  if (!entry && path === "/api/v1/auth/me") {
    entry = { status: 200, body: snapshot.session };
  }
  if (!entry && method === "POST" && path === "/api/v1/auth/login") {
    entry = { status: 200, body: { access_token: "showcase-recorded-session" } };
  }
  if (!entry && (method === "POST" || method === "PATCH")) {
    throw new ApiError(
      JSON.stringify({ detail: "showcase_read_only" }),
      403,
    );
  }
  if (!entry && method === "GET" && path.endsWith("/extractions")) {
    entry = { status: 200, body: [{ version: 1, extraction_method: "hybrid" }] };
  }
  if (!entry) {
    throw new ApiError(JSON.stringify({ detail: `showcase_miss:${key}` }), 404);
  }
  if (entry.status >= 400) {
    throw new ApiError(JSON.stringify(entry.body), entry.status);
  }
  return entry.body as T;
}