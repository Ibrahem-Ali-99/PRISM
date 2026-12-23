"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { ChevronRight } from "lucide-react";
import { Status } from "@/components/prism/Status";
import { EmptyNote } from "@/components/prism/Panel";
import { Chips, Heading, SearchField } from "@/components/workspace/layout";
import { Notice } from "@/components/workspace/parts";
import { api, DocumentRow } from "@/lib/api";
import { displayName, humanize, money, reasonText, reviewState } from "@/lib/present";
import { fieldValue, payloadOf } from "@/lib/records";

type Queue = "person" | "clear" | "none";

const QUEUES: { id: Queue; title: string; note: string }[] = [
  { id: "person", title: "Needs a person", note: "Flagged values, validation issues or failed processing." },
  { id: "clear", title: "No issues flagged", note: "Nothing was flagged. This is not an approval." },
  { id: "none", title: "Nothing to review", note: "Duplicates and files still waiting for extraction." },
];

function queueOf(doc: DocumentRow): Queue {
  const { tone } = reviewState(doc);
  return tone === "neutral" ? "none" : tone === "success" ? "clear" : "person";
}

const method = (doc: DocumentRow) =>
  doc.is_sample ? "Sample fixture" : humanize(payloadOf(doc).extraction_method ?? "Not extracted");

export default function ExtractionReviewIndexPage() {
  const [items, setItems] = useState<DocumentRow[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [queue, setQueue] = useState<Queue | "all">("all");
  const [q, setQ] = useState("");

  useEffect(() => {
    api.documents().then((data) => setItems(data.items)).catch(() => setFailed(true));
  }, []);

  const matching = (items ?? []).filter((doc) => `${doc.filename} ${fieldValue(doc, "vendor")}`.toLowerCase().includes(q.toLowerCase()));

  return (
    <div className="space-y-4">
      <Heading title="Extraction review" description="Check what was read from each document against the file itself." />
      {failed ? <Notice tone="danger">Failed to load documents.</Notice> : null}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <Chips
          label="Review queue"
          value={queue}
          onChange={setQueue}
          options={[
            { value: "all", label: "All", count: matching.length },
            ...QUEUES.map((entry) => ({ value: entry.id, label: entry.title, count: matching.filter((doc) => queueOf(doc) === entry.id).length })),
          ]}
        />
        <SearchField value={q} onChange={setQ} label="Search file or supplier" />
      </div>
      {!items && !failed ? <EmptyNote>Loading documents…</EmptyNote> : null}
      {items && !matching.length ? <EmptyNote>No documents match.</EmptyNote> : null}
      {QUEUES.filter((entry) => queue === "all" || queue === entry.id).map((entry) => {
        const docs = matching.filter((doc) => queueOf(doc) === entry.id);
        if (!docs.length) return null;
        return (
          <section key={entry.id} aria-label={entry.title}>
            <h2 className="text-[14px] font-semibold">{entry.title} <span className="font-normal text-muted-foreground tabular-nums">{docs.length}</span></h2>
            <p className="mb-2 text-[12.5px] text-muted-foreground">{entry.note}</p>
            <ul className="grid gap-2 @[900px]/main:grid-cols-2">
              {docs.map((doc) => {
                const state = reviewState(doc);
                const total = fieldValue(doc, "total_due") || fieldValue(doc, "total");
                return (
                  <li key={doc.id} className="min-w-0">
                    <Link href={`/extraction-review/${doc.id}`} className="group flex h-full min-w-0 items-center gap-3 rounded-lg border bg-card px-4 py-3 shadow-(--shadow) hover:border-brand/50">
                      <span className="min-w-0 flex-1">
                        <span className="block truncate text-[13.5px] font-medium">{displayName(doc.filename)}</span>
                        <span className="block truncate text-[12.5px] text-muted-foreground">
                          {[fieldValue(doc, "vendor"), total ? money(total) : "", method(doc)].filter(Boolean).join(" · ")}
                        </span>
                        <span className="mt-1.5 flex flex-wrap items-center gap-1.5">
                          <Status tone={state.tone}>{state.label}</Status>
                          {state.reasons[0] ? (
                            <span className="text-[12px] text-muted-foreground">
                              {reasonText(state.reasons[0])}{state.reasons.length > 1 ? ` and ${state.reasons.length - 1} more` : ""}
                            </span>
                          ) : null}
                        </span>
                      </span>
                      <ChevronRight aria-hidden="true" className="size-4 shrink-0 text-muted-foreground group-hover:text-brand" />
                    </Link>
                  </li>
                );
              })}
            </ul>
          </section>
        );
      })}
    </div>
  );
}
