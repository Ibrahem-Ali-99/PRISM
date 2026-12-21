import { clientBasePath } from "./config";

export type ShowcaseEntry = { status: number; body: unknown };

export type ShowcaseSnapshot = {
  recorded_at: string;
  label: string;
  session: { email: string; role: string; full_name: string };
  responses: Record<string, ShowcaseEntry>;
};

let cache: ShowcaseSnapshot | null = null;

export async function loadShowcaseSnapshot(): Promise<ShowcaseSnapshot> {
  if (cache) return cache;
  const res = await fetch(`${clientBasePath()}/showcase/fixtures/snapshot.json`);
  if (!res.ok) throw new Error("Showcase fixture missing");
  cache = (await res.json()) as ShowcaseSnapshot;
  return cache;
}

export function showcaseKey(method: string, path: string): string {
  const base = path.split("?")[0];
  return `${method.toUpperCase()} ${base}`;
}