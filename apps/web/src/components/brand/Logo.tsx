/** Three records (invoice, order, receipt) entering a prism and leaving as one matched result. */
export function LogoMark({ className = "size-7" }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" className={className} aria-hidden="true">
      <rect width="32" height="32" rx="7" fill="#3346c4" />
      <path d="M16 6 26 24H6Z" fill="none" stroke="#fff" strokeWidth="2" strokeLinejoin="round" />
      <path d="M2 13l10 3M2 17h9M2 21l8-3" stroke="#aeb9ff" strokeWidth="1.5" />
      <path d="M20 17h11" stroke="#fff" strokeWidth="2" />
    </svg>
  );
}

export function Logo({ tone = "dark" }: { tone?: "dark" | "light" }) {
  return (
    <span className="inline-flex items-center gap-2.5">
      <LogoMark />
      <span className={`text-[17px] font-semibold tracking-[0.06em] ${tone === "light" ? "text-white" : "text-foreground"}`}>
        PRISM
      </span>
    </span>
  );
}
