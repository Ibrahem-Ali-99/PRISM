import { readFileSync } from "node:fs";
import path from "node:path";

export function showcaseDocumentIds(): string[] {
  if (process.env.NEXT_PUBLIC_SHOWCASE_MODE !== "1") {
    return [];
  }
  try {
    const snapPath = path.join(
      process.cwd(),
      "public",
      "showcase",
      "fixtures",
      "snapshot.json",
    );
    const snap = JSON.parse(readFileSync(snapPath, "utf8")) as {
      responses?: Record<string, { body?: { items?: { id: string }[] } }>;
    };
    const items = snap.responses?.["GET /api/v1/documents"]?.body?.items ?? [];
    return items.map((d) => d.id).filter(Boolean);
  } catch {
    return [];
  }
}