"use client";

export function ShowcaseBanner() {
  return (
    <div
      className="px-5 py-2 text-[12px] text-center border-b"
      style={{ background: "#fff8e6", borderColor: "#f0d78c", color: "#5c4a00" }}
    >
      <strong>Recorded demonstration</strong> — metrics and documents are frozen fixtures. No live ERP writes or
      uploads; mutations are disabled in this mode.
    </div>
  );
}