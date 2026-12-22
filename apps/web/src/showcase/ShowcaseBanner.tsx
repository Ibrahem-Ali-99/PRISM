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
        Document and reconciliation records were captured before the reconciliation fixes; a recorded &ldquo;passed&rdquo;
        or &ldquo;ready&rdquo; status, or an invoiced quantity of 0, may be a result of those defects. Do not read them as current
        behaviour.
      </span>
    </div>
  );
}