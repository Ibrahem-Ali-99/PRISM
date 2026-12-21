import { SHOWCASE_BASE_PATH } from "./config";

const manifestCache: { promise?: Promise<Record<string, string>> } = {};

async function loadPreviewManifest(): Promise<Record<string, string>> {
  const res = await fetch(`${SHOWCASE_BASE_PATH}/showcase/previews/manifest.json`, {
    cache: "force-cache",
  });
  if (!res.ok) return {};
  return (await res.json()) as Record<string, string>;
}

function manifest(): Promise<Record<string, string>> {
  if (!manifestCache.promise) {
    manifestCache.promise = loadPreviewManifest();
  }
  return manifestCache.promise;
}

export async function showcasePreviewUrl(
  docId: string,
  filename: string,
  contentType: string,
): Promise<string | null> {
  const map = await manifest();
  const file =
    map[docId] ??
    map[filename] ??
    (contentType === "application/pdf" ? map.__default_pdf : undefined) ??
    (contentType.startsWith("image/") ? map.__default_image : undefined);
  if (!file) return null;
  return `${SHOWCASE_BASE_PATH}/showcase/previews/${file}`;
}