export function MetricCard({
  label,
  value,
  hint,
}: {
  label: string;
  value: string | number;
  hint?: string;
}) {
  return (
    <div className="prism-card p-4">
      <div className="text-[11px] uppercase tracking-[0.06em] text-[color:var(--text-muted)]">{label}</div>
      <div className="mt-2 text-[26px] font-semibold tabular-nums tracking-tight">{value}</div>
      {hint ? <p className="mt-1 text-[12px] text-[color:var(--text-muted)]">{hint}</p> : null}
    </div>
  );
}