import { AlertTriangle, Check, CircleDashed, CircleX, Clock, FileWarning, Info, type LucideIcon } from "lucide-react";
import { cn } from "cn";
import { reviewState, type Tone } from "@/lib/present";

// Softened palette tones. "info" shares the slate of "neutral": it asks nothing of the reader.
const TONES: Record<Tone, { bar: string; text: string; Icon: LucideIcon }> = {
  success: { bar: "bg-(--chart-2)/80", text: "text-success", Icon: Check },
  warning: { bar: "bg-(--chart-3)/80", text: "text-warning", Icon: AlertTriangle },
  danger: { bar: "bg-(--chart-4)/70", text: "text-danger", Icon: CircleX },
  info: { bar: "bg-(--chart-5)/80", text: "text-muted-foreground", Icon: Info },
  neutral: { bar: "bg-(--chart-5)/80", text: "text-muted-foreground", Icon: CircleDashed },
};

export type BreakdownRow = {
  label: string;
  count: number;
  tone: Tone;
  Icon?: LucideIcon;
  /** Parts of the count, drawn inside the same bar and written out beneath it. */
  parts?: { label: string; count: number; tone: Tone }[];
};

export function tally<T>(items: T[], key: (item: T) => string): [string, number][] {
  const counts = new Map<string, number>();
  for (const item of items) counts.set(key(item), (counts.get(key(item)) ?? 0) + 1);
  return [...counts].sort((a, b) => b[1] - a[1]);
}

// Two states share the danger tone, so each also has its own icon.
const STATE_ICONS: Record<string, LucideIcon> = { "Validation issues": FileWarning, "Awaiting extraction": Clock };

export function reviewStateRows(documents: Parameters<typeof reviewState>[0][]): BreakdownRow[] {
  const tones = new Map(documents.map((doc) => [reviewState(doc).label, reviewState(doc).tone]));
  return tally(documents, (doc) => reviewState(doc).label).map(([label, count]) => ({
    label,
    count,
    tone: tones.get(label) ?? "neutral",
    Icon: STATE_ICONS[label],
  }));
}

const share = (count: number, total: number) => {
  const percent = (count / total) * 100;
  return percent > 0 && percent < 1 ? "<1%" : `${Math.round(percent)}%`;
};

/** Counts as a list: each bar's track is the whole total, and every value is written out. */
export function Breakdown({ rows, total, label, className }: { rows: BreakdownRow[]; total: number; label: string; className?: string }) {
  return (
    <ul data-breakdown aria-label={label} className={cn("@container", className)}>
      {rows.map((row) => {
        const Icon = row.Icon ?? TONES[row.tone].Icon;
        const parts = row.parts ?? [{ label: row.label, count: row.count, tone: row.tone }];
        return (
          <li
            key={row.label}
            className="grid min-h-11 grid-cols-[minmax(0,1fr)_auto] content-center items-center gap-x-4 gap-y-1.5 py-1 text-[13px] @[440px]:grid-cols-[12rem_minmax(0,1fr)_5rem]"
          >
            <span className="flex min-w-0 items-center gap-2">
              <Icon aria-hidden="true" className={cn("size-4 shrink-0", TONES[row.tone].text)} />
              <span>{row.label}</span>
            </span>
            <span className="col-span-2 row-start-2 min-w-0 @[440px]:col-span-1 @[440px]:col-start-2 @[440px]:row-start-1">
              <span aria-hidden="true" className="flex h-2 overflow-hidden rounded-full bg-muted">
                {parts.map((part) => (
                  <span key={part.label} className={cn("h-full", TONES[part.tone].bar)} style={{ width: `${(part.count / total) * 100}%` }} />
                ))}
              </span>
              {row.parts ? (
                <span className="mt-1 flex flex-wrap gap-x-3 text-[12px] text-muted-foreground">
                  {row.parts.filter((part) => part.count).map((part) => (
                    <span key={part.label} className="inline-flex items-center gap-1.5">
                      <span aria-hidden="true" className={cn("size-2 rounded-full", TONES[part.tone].bar)} />
                      {part.label} <span className="font-semibold tabular-nums">{part.count}</span>
                    </span>
                  ))}
                </span>
              ) : null}
            </span>
            <span className="col-start-2 row-start-1 flex justify-end gap-2 tabular-nums @[440px]:col-start-3">
              <span className="font-semibold">{row.count}</span>
              <span className="sr-only">of {total},</span>
              <span className="w-9 text-right text-muted-foreground">{share(row.count, total)}</span>
            </span>
          </li>
        );
      })}
    </ul>
  );
}
