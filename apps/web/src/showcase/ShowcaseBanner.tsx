"use client";

export function ShowcaseBanner() {
  return (
    <div
      className="px-5 py-2 text-[12px] text-center border-b"
      style={{ background: "#fff8e6", borderColor: "#f0d78c", color: "#5c4a00" }}
    >
      <strong>Recorded demonstration</strong> — metrics and documents are frozen fixtures. No live ERP writes or
      uploads; mutations are disabled in this mode.
      <span className="block">
        Reconciliation records and benchmark panels were captured before the line-item fixes; a recorded &ldquo;passed&rdquo;
        or an invoiced quantity of 0 may be a result of those defects. Benchmark tables headed &ldquo;Superseded&rdquo;
        are superseded.
      </span>
    </div>
  );
}