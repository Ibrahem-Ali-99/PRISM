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
  const base = process.env.NEXT_PUBLIC_SHOWCASE_BASE_PATH ?? "";
  const res = await fetch(`${base}/showcase/fixtures/snapshot.json`);
  if (!res.ok) throw new Error("Showcase fixture missing");
  cache = (await res.json()) as ShowcaseSnapshot;
  return cache;
}

export function showcaseKey(method: string, path: string): string {
  const base = path.split("?")[0];
  return `${method.toUpperCase()} ${base}`;
}