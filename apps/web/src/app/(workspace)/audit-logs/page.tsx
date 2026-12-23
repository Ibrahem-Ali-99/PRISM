"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { EmptyNote } from "@/components/prism/Panel";
import { Chips, Heading, SearchField, SplitView } from "@/components/workspace/layout";
import { Facts, ListRow, Notice } from "@/components/workspace/parts";
import { api } from "@/lib/api";
import { humanize, when } from "@/lib/present";

type Event = Awaited<ReturnType<typeof api.audit>>[number] & { details?: Record<string, unknown> | null };

const action = (event: Event) => humanize(event.action.replace(/\./g, " "));
const day = (iso: string) => new Date(iso).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" });
const time = (iso: string) => new Date(iso).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit", second: "2-digit" });
const subject = (event: Event) => String(event.details?.filename ?? `${humanize(event.resource_type)} ${event.resource_id.slice(0, 8)}`);

function Detail({ event }: { event: Event }) {
  return (
    <div className="space-y-3 p-4">
      <div>
        <h2 className="text-[16px] font-semibold">{action(event)}</h2>
        <p className="text-[12.5px] text-muted-foreground">{when(event.created_at)}</p>
      </div>
      <Facts
        rows={[
          ["Event", <span key="action" className="font-mono text-[12px]">{event.action}</span>],
          ["Resource", humanize(event.resource_type)],
          ["Resource ID", <span key="id" className="font-mono text-[12px] break-all">{event.resource_id}</span>],
          ...Object.entries(event.details ?? {}).map(([key, value]): [string, React.ReactNode] => [
            humanize(key),
            <span key={key} className="break-all">{typeof value === "object" ? JSON.stringify(value) : String(value)}</span>,
          ]),
        ]}
      />
      {event.resource_type === "document" ? (
        <Link href={`/documents/${event.resource_id}`} className="text-[13px] text-brand hover:underline">Open document</Link>
      ) : null}
    </div>
  );
}

export default function AuditLogsPage() {
  const [events, setEvents] = useState<Event[] | null>(null);
  const [error, setError] = useState("");
  const [kind, setKind] = useState("");
  const [q, setQ] = useState("");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [open, setOpen] = useState(false);

  useEffect(() => {
    api.audit().then(setEvents).catch(() => setError("Audit log access requires admin or reviewer role."));
  }, []);

  const all = events ?? [];
  const needle = q.toLowerCase();
  const visible = all
    .filter((event) => (!kind || event.action === kind) && (!needle || `${event.action} ${event.resource_id} ${subject(event)}`.toLowerCase().includes(needle)))
    .sort((a, b) => b.created_at.localeCompare(a.created_at));
  const selected = visible.find((event) => event.id === selectedId) ?? visible[0];
  const days = [...new Set(visible.map((event) => day(event.created_at)))];

  return (
    <div className="space-y-4">
      <Heading title="Audit log" description="Operational events recorded by the API, newest first. Entries cannot be edited here." />
      {error ? <Notice tone="danger">{error}</Notice> : null}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <Chips
          label="Action"
          value={kind}
          onChange={setKind}
          options={[
            { value: "", label: "All events", count: all.length },
            ...[...new Set(all.map((event) => event.action))].map((value) => ({
              value,
              label: humanize(value.replace(/\./g, " ")),
              count: all.filter((event) => event.action === value).length,
            })),
          ]}
        />
        <SearchField value={q} onChange={setQ} label="Search events" />
      </div>
      <SplitView
        title="Event"
        open={open}
        onOpenChange={setOpen}
        list={
          <div className="overflow-hidden rounded-lg border bg-card shadow-(--shadow)">
            {!events && !error ? <EmptyNote>Loading events…</EmptyNote> : null}
            {events && !visible.length ? <EmptyNote>No events match.</EmptyNote> : null}
            {days.map((label) => (
              <section key={label} aria-label={label}>
                <h2 className="border-b bg-muted/50 px-4 py-1.5 text-[12.5px] font-semibold">{label}</h2>
                <ol className="divide-y border-b">
                  {visible.filter((event) => day(event.created_at) === label).map((event) => (
                    <ListRow key={event.id} selected={event.id === selected?.id} onSelect={() => { setSelectedId(event.id); setOpen(true); }}>
                      <span className="flex items-baseline gap-3">
                        <span className="shrink-0 font-mono text-[12px] text-muted-foreground tabular-nums">{time(event.created_at)}</span>
                        <span className="min-w-0">
                          <span className="block text-[13.5px] font-medium">{action(event)}</span>
                          <span className="block truncate text-[12.5px] text-muted-foreground">{subject(event)}</span>
                        </span>
                      </span>
                    </ListRow>
                  ))}
                </ol>
              </section>
            ))}
          </div>
        }
        detail={selected ? <Detail event={selected} /> : <EmptyNote>Select an event.</EmptyNote>}
      />
    </div>
  );
}
