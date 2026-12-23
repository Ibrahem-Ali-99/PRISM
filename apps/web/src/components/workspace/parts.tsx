import { Card } from "@/components/ui/card";

/** A titled region of a workspace. */
export function Block({ title, note, actions, children, className = "" }: {
  title: string;
  note?: React.ReactNode;
  actions?: React.ReactNode;
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <Card className={`min-w-0 gap-0 overflow-hidden rounded-lg py-0 shadow-(--shadow) ${className}`}>
      <div className="flex flex-wrap items-center justify-between gap-2 border-b px-4 py-2.5">
        <div className="min-w-0">
          <h2 className="text-[14px] font-semibold">{title}</h2>
          {note ? <p className="text-[12.5px] text-muted-foreground">{note}</p> : null}
        </div>
        {actions ? <div className="flex flex-wrap gap-2">{actions}</div> : null}
      </div>
      {children}
    </Card>
  );
}

export function Facts({ rows }: { rows: [string, React.ReactNode][] }) {
  return (
    <dl className="divide-y text-[13px]">
      {rows.map(([name, value]) => (
        <div key={name} className="grid grid-cols-[minmax(96px,34%)_1fr] gap-3 py-1.5">
          <dt className="text-muted-foreground">{name}</dt>
          <dd className="min-w-0 font-medium break-words">{value}</dd>
        </div>
      ))}
    </dl>
  );
}

export function Notice({ tone = "info", children }: { tone?: "info" | "warning" | "danger"; children: React.ReactNode }) {
  const styles = {
    info: "border-brand/20 bg-brand-soft text-foreground",
    warning: "border-warning/25 bg-warning-soft text-warning",
    danger: "border-danger/25 bg-danger-soft text-danger",
  };
  return (
    <p role={tone === "danger" ? "alert" : "status"} className={`rounded-md border px-3 py-2 text-[13px] ${styles[tone]}`}>
      {children}
    </p>
  );
}

export function ListRow({ selected, onSelect, children, className = "" }: {
  selected: boolean;
  onSelect: () => void;
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <li>
      <button
        type="button"
        aria-pressed={selected}
        onClick={onSelect}
        className={`w-full min-w-0 px-4 py-2.5 text-left hover:bg-muted/60 aria-pressed:bg-brand-soft aria-pressed:shadow-[inset_3px_0_0_var(--accent)] ${className}`}
      >
        {children}
      </button>
    </li>
  );
}
