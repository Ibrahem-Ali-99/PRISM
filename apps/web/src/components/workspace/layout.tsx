"use client";

import { useSyncExternalStore } from "react";
import { Search } from "lucide-react";
import { Input } from "@/components/ui/input";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";

export function Heading({ title, description, actions }: { title: string; description?: React.ReactNode; actions?: React.ReactNode }) {
  return (
    <header className="flex flex-wrap items-start justify-between gap-3">
      <div className="min-w-0">
        <h1 className="text-[22px] font-semibold tracking-[-0.015em] break-words">{title}</h1>
        {description ? <p className="mt-0.5 max-w-[72ch] text-[13.5px] text-muted-foreground">{description}</p> : null}
      </div>
      {actions ? <div className="flex flex-wrap items-center gap-2">{actions}</div> : null}
    </header>
  );
}

export type StripItem = {
  label: string;
  value: React.ReactNode;
  hint?: React.ReactNode;
  tone?: "danger" | "warning" | "success";
  active?: boolean;
  onClick?: () => void;
};

const VALUE_TONE = { danger: "text-danger", warning: "text-warning", success: "text-success" };

/** One ruled band of figures. A figure with onClick filters the workspace below it. */
export function StatStrip({ items, label }: { items: StripItem[]; label: string }) {
  return (
    <section aria-label={label} className="grid grid-cols-2 gap-px overflow-hidden rounded-lg border bg-border shadow-(--shadow) @[720px]/main:auto-cols-fr @[720px]/main:grid-flow-col @[720px]/main:grid-cols-none">
      {items.map((item) => {
        const body = (
          <>
            <span className="text-[12.5px] text-muted-foreground">{item.label}</span>
            <span className={`text-[24px] leading-8 font-semibold tabular-nums ${item.tone ? VALUE_TONE[item.tone] : ""}`}>{item.value}</span>
            {item.hint ? <span className="text-[12px] text-muted-foreground">{item.hint}</span> : null}
          </>
        );
        const className = "flex min-w-0 flex-col items-start bg-card px-4 py-3 text-left last:odd:col-span-2 @[720px]/main:last:odd:col-span-1";
        return item.onClick ? (
          <button key={item.label} type="button" aria-pressed={item.active} onClick={item.onClick} className={`${className} hover:bg-muted/50 aria-pressed:bg-brand-soft aria-pressed:shadow-[inset_0_-2px_0_var(--accent)]`}>
            {body}
          </button>
        ) : (
          <div key={item.label} className={className}>{body}</div>
        );
      })}
    </section>
  );
}

export function Chips<T extends string>({ label, value, options, onChange }: {
  label: string;
  value: T;
  options: { value: T; label: string; count?: number }[];
  onChange: (value: T) => void;
}) {
  return (
    <div role="group" aria-label={label} className="flex flex-wrap gap-1.5">
      {options.map((option) => (
        <button
          key={option.value}
          type="button"
          aria-pressed={option.value === value}
          onClick={() => onChange(option.value)}
          className="inline-flex h-8 items-center gap-1.5 rounded-md border bg-card px-2.5 text-[13px] hover:bg-muted aria-pressed:border-brand aria-pressed:bg-brand-soft aria-pressed:text-brand"
        >
          {option.label}
          {option.count !== undefined ? <span className="text-[11.5px] tabular-nums opacity-70">{option.count}</span> : null}
        </button>
      ))}
    </div>
  );
}

export function SearchField({ value, onChange, label }: { value: string; onChange: (value: string) => void; label: string }) {
  return (
    <label className="relative block w-full max-w-xs">
      <span className="sr-only">{label}</span>
      <Search aria-hidden="true" className="absolute top-2 left-2.5 size-4 text-muted-foreground" />
      <Input type="search" value={value} onChange={(event) => onChange(event.target.value)} placeholder={label} className="h-8 bg-card pl-8 text-[13px]" />
    </label>
  );
}

const WIDE = "(min-width: 1280px)";
function useWide() {
  return useSyncExternalStore(
    (notify) => {
      const query = window.matchMedia(WIDE);
      query.addEventListener("change", notify);
      return () => query.removeEventListener("change", notify);
    },
    () => window.matchMedia(WIDE).matches,
    () => true,
  );
}

/** A list with the selected record beside it on wide screens, and in a sheet on narrow ones. */
export function SplitView({ list, detail, title, open, onOpenChange }: {
  list: React.ReactNode;
  detail: React.ReactNode;
  title: string;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  const wide = useWide();
  return (
    <div className="grid min-w-0 items-start gap-4 xl:grid-cols-[minmax(0,1fr)_minmax(360px,440px)]">
      <div className="min-w-0">{list}</div>
      {wide ? (
        <aside aria-label={title} className="sticky top-4 max-h-[calc(100vh-2rem)] min-w-0 overflow-y-auto rounded-lg border bg-card shadow-(--shadow)">
          {detail}
        </aside>
      ) : (
        <Sheet open={open} onOpenChange={onOpenChange}>
          <SheetContent className="w-full gap-0 overflow-y-auto sm:max-w-lg">
            <SheetHeader className="border-b">
              <SheetTitle>{title}</SheetTitle>
              <SheetDescription className="sr-only">Details of the selected record</SheetDescription>
            </SheetHeader>
            {detail}
          </SheetContent>
        </Sheet>
      )}
    </div>
  );
}
