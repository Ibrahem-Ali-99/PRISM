const TONES: Record<string, { bg: string; fg: string }> = {
  ready: { bg: "#e6f4ef", fg: "var(--success)" },
  passed: { bg: "#e6f4ef", fg: "var(--success)" },
  approved: { bg: "#e6f4ef", fg: "var(--success)" },
  succeeded: { bg: "#e6f4ef", fg: "var(--success)" },
  warning: { bg: "#fff7e6", fg: "var(--warning)" },
  processing: { bg: "#e8f0fa", fg: "var(--accent)" },
  queued: { bg: "#eef2f6", fg: "var(--text-muted)" },
  pending: { bg: "#fff7e6", fg: "var(--warning)" },
  failed: { bg: "#fdecec", fg: "var(--danger)" },
  rejected: { bg: "#fdecec", fg: "var(--danger)" },
  duplicate: { bg: "#eef2f6", fg: "var(--text-muted)" },
  conflict: { bg: "#fff7e6", fg: "var(--warning)" },
  ambiguous: { bg: "#fff7e6", fg: "var(--warning)" },
};

export function StatusBadge({ status }: { status: string }) {
  const key = (status || "unknown").toLowerCase().replace(/\s+/g, "_");
  const tone = TONES[key] ?? { bg: "#eef2f6", fg: "var(--text-muted)" };
  return (
    <span
      className="inline-flex items-center rounded px-2 py-0.5 text-[11px] font-medium uppercase tracking-[0.04em]"
      style={{ background: tone.bg, color: tone.fg }}
    >
      {status.replace(/_/g, " ")}
    </span>
  );
}