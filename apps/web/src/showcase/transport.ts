import { ApiError } from "@/lib/api";
import { loadShowcaseSnapshot, showcaseKey } from "./loader";

export async function showcaseRequest<T>(path: string, init?: RequestInit): Promise<T> {
  const snapshot = await loadShowcaseSnapshot();
  const method = (init?.method ?? "GET").toUpperCase();
  // Refuse writes before looking at the recording, so none can ever be answered with a success.
  if (method !== "GET" && path !== "/api/v1/auth/login") {
    throw new ApiError(JSON.stringify({ detail: "showcase_read_only" }), 403);
  }
  const key = showcaseKey(method, path);
  let entry = snapshot.responses[key];

  if (!entry && path === "/api/v1/auth/me") {
    entry = { status: 200, body: snapshot.session };
  }
  if (!entry && method === "POST" && path === "/api/v1/auth/login") {
    entry = { status: 200, body: { access_token: "showcase-recorded-session" } };
  }
  // Only some documents had a detail response recorded; the list holds the same record for the rest.
  const documentId = method === "GET" ? /^\/api\/v1\/documents\/([^/?]+)$/.exec(path)?.[1] : undefined;
  if (!entry && documentId) {
    const list = snapshot.responses[showcaseKey("GET", "/api/v1/documents")]?.body as
      | { items?: { id: string }[] }
      | undefined;
    const item = list?.items?.find((row) => row.id === documentId);
    if (item) entry = { status: 200, body: item };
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