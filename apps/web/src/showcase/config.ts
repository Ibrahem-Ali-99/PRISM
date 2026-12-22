/** Inlined at build time when present; GitHub Pages hosts are always recorded showcase. */
export const SHOWCASE_MODE =
  process.env.NEXT_PUBLIC_SHOWCASE_MODE === "1" ||
  (typeof window !== "undefined" && /github\.io$/i.test(window.location.hostname));

export function isShowcaseClient(): boolean {
  if (process.env.NEXT_PUBLIC_SHOWCASE_MODE === "1") return true;
  if (typeof window === "undefined") return false;
  return /github\.io$/i.test(window.location.hostname);
}

/** Spread onto every control that writes: the recorded demo has nothing to write to. */
export const writeControlProps: { disabled?: boolean; title?: string } = isShowcaseClient()
  ? { disabled: true, title: "Disabled in the recorded demo" }
  : {};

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