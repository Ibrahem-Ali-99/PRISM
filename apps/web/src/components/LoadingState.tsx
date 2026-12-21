export function LoadingState({ label = "Loading" }: { label?: string }) {
  return (
    <div className="prism-card p-8 flex flex-col items-center justify-center gap-3 text-[color:var(--text-muted)]">
      <div
        className="h-8 w-8 rounded-full border-2 border-[color:var(--border)] border-t-[color:var(--accent)] animate-spin"
        aria-hidden
      />
      <span className="text-[13px]">{label}…</span>
    </div>
  );
}