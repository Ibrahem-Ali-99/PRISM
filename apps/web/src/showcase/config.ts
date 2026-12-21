/** Inlined at build time by Next.js (`NEXT_PUBLIC_*`). */
export const SHOWCASE_MODE = process.env.NEXT_PUBLIC_SHOWCASE_MODE === "1";

/** GitHub Pages project sites need `/PRISM` even if env inlining is empty in some chunks. */
export function clientBasePath(): string {
  if (typeof window !== "undefined") {
    const first = window.location.pathname.split("/").filter(Boolean)[0];
    if (first) return `/${first}`;
  }
  return (
    process.env.NEXT_PUBLIC_BASE_PATH ??
    process.env.NEXT_PUBLIC_SHOWCASE_BASE_PATH ??
    ""
  );
}