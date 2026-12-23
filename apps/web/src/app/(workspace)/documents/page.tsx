"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { FileImage, FileText, Upload } from "lucide-react";
import { Status } from "@/components/prism/Status";
import { EmptyNote } from "@/components/prism/Panel";
import { DocumentViewer } from "@/components/review/DocumentViewer";
import { Button } from "@/components/ui/button";
import { Chips, Heading, SearchField, SplitView } from "@/components/workspace/layout";
import { Facts, ListRow, Notice } from "@/components/workspace/parts";
import { useDocumentPreview } from "@/hooks/useDocumentPreview";
import { api, DocumentRow } from "@/lib/api";
import { displayName, fieldLabel, money, processingStatus, reasonText, reviewState, when } from "@/lib/present";
import { fieldValue, highlightsOf, payloadOf } from "@/lib/records";
import { writeControlProps } from "@/showcase/config";

const STATUSES = ["ready", "queued", "processing", "duplicate", "failed"];

function summary(doc: DocumentRow): string {
  if (doc.status === "failed") return payloadOf(doc).processing_error ?? "Processing failed";
  const total = fieldValue(doc, "total_due") || fieldValue(doc, "total");
  const parts = [fieldValue(doc, "vendor"), fieldValue(doc, "invoice_number"), total ? money(total) : ""].filter(Boolean);
  return parts.length ? parts.join(" · ") : "No values extracted";
}

function Inspector({ doc }: { doc: DocumentRow }) {
  const url = useDocumentPreview(doc);
  const [activeKey, setActiveKey] = useState<string | null>(null);
  const state = reviewState(doc);
  const processing = processingStatus(doc.status);
  const fields = Object.entries(payloadOf(doc).fields ?? {});
  // Source positions come from the single-document record, as on the detail and review screens;
  // the list record can lack them.
  const [detail, setDetail] = useState<DocumentRow | null>(null);
  useEffect(() => {
    api.document(doc.id).then(setDetail).catch(() => setDetail(null));
  }, [doc.id]);
  return (
    <div className="space-y-3 p-4">
      <div className="space-y-1.5">
        <h2 className="text-[15px] font-semibold break-all">{displayName(doc.filename)}</h2>
        <div className="flex flex-wrap gap-1.5">
          <Status tone={processing.tone}>{processing.label}</Status>
          <Status tone={state.tone}>{state.label}</Status>
          {doc.is_sample ? <Status tone="neutral">Synthetic</Status> : null}
        </div>
      </div>
      <div className="flex flex-wrap gap-2">
        <Button asChild size="sm"><Link href={`/extraction-review/${doc.id}`}>Review extraction</Link></Button>
        <Button asChild size="sm" variant="outline"><Link href={`/documents/${doc.id}`}>Document details</Link></Button>
      </div>
      <div className="flex h-[340px] flex-col [&>section]:min-h-0 [&>section]:flex-1 [&>section>div:nth-child(2)]:flex-1 [&_h2]:sr-only">
        <DocumentViewer key={doc.id} url={url} isImage={doc.content_type.startsWith("image/")} highlights={highlightsOf(detail ?? doc)} activeKey={activeKey} onSelect={setActiveKey} />
      </div>
      {state.reasons.length ? (
        <ul className="list-disc space-y-0.5 rounded-md border border-warning/25 bg-warning-soft py-2 pr-3 pl-7 text-[13px] text-warning">
          {state.reasons.map((reason) => <li key={reason}>{reasonText(reason)}</li>)}
        </ul>
      ) : null}
      {fields.length ? (
        <Facts rows={fields.map(([key]) => [fieldLabel(key), fieldValue(doc, key) || "—"])} />
      ) : null}
      <Facts
        rows={[
          ["Received", when(doc.created_at)],
          ["Type", doc.content_type],
          ["Size", `${doc.byte_size.toLocaleString()} bytes`],
          ["SHA-256", <span key="hash" className="font-mono text-[12px]" title={doc.content_sha256}>{doc.content_sha256.slice(0, 16)}…</span>],
        ]}
      />
    </div>
  );
}

export default function DocumentsPage() {
  const [items, setItems] = useState<DocumentRow[] | null>(null);
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [open, setOpen] = useState(false);
  const [message, setMessage] = useState<{ text: string; tone: "info" | "danger" } | null>(null);
  const [version, setVersion] = useState(0);

  useEffect(() => {
    let live = true;
    const timer = setTimeout(() => {
      api
        .documents({ q: q || undefined })
        .then((data) => live && setItems(data.items))
        .catch(() => live && setMessage({ text: "Failed to load documents.", tone: "danger" }));
    }, q ? 250 : 0);
    return () => {
      live = false;
      clearTimeout(timer);
    };
  }, [q, version]);

  async function onUpload(file: File) {
    setMessage(null);
    const doc = await api.upload(file);
    setMessage({
      tone: "info",
      text: doc.status === "duplicate"
        ? `Duplicate detected (SHA-256 ${doc.content_sha256.slice(0, 12)}…).`
        : `Uploaded ${doc.filename} (${doc.status}).`,
    });
    setVersion((current) => current + 1);
  }

  // The recorded demo answers every query with the full list, so the filters are applied here too.
  const needle = q.toLowerCase();
  const matching = (items ?? []).filter((doc) => !needle || `${doc.filename} ${doc.content_sha256}`.toLowerCase().includes(needle));
  const visible = matching.filter((doc) => !status || doc.status === status);
  const selected = visible.find((doc) => doc.id === selectedId) ?? visible[0];

  return (
    <div className="space-y-4">
      <Heading
        title="Documents"
        description="Every file received, what was read from it and what still needs a person."
        actions={
          <Button asChild>
            <label title={writeControlProps.title} className="cursor-pointer has-[:disabled]:cursor-not-allowed has-[:disabled]:opacity-50">
              <Upload /> Upload document
              <input
                {...writeControlProps}
                type="file"
                className="sr-only"
                onChange={(event) => {
                  const file = event.target.files?.[0];
                  if (file) onUpload(file).catch(() => setMessage({ text: "Upload failed.", tone: "danger" }));
                }}
              />
            </label>
          </Button>
        }
      />
      {message ? <Notice tone={message.tone}>{message.text}</Notice> : null}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <Chips
          label="Processing status"
          value={status}
          onChange={setStatus}
          options={[
            { value: "", label: "All", count: matching.length },
            ...STATUSES.map((value) => ({ value, label: processingStatus(value).label, count: matching.filter((doc) => doc.status === value).length }))
              .filter((option) => option.count || option.value === status),
          ]}
        />
        <SearchField value={q} onChange={setQ} label="Search filename or hash" />
      </div>
      <SplitView
        title="Document"
        open={open}
        onOpenChange={setOpen}
        list={
          <div className="overflow-hidden rounded-lg border bg-card shadow-(--shadow)">
            {!items ? <EmptyNote>Loading documents…</EmptyNote> : !visible.length ? <EmptyNote>No documents match these filters.</EmptyNote> : null}
            <ul className="divide-y">
              {visible.map((doc) => {
                const Icon = doc.content_type.startsWith("image/") ? FileImage : FileText;
                const state = reviewState(doc);
                const processing = processingStatus(doc.status);
                return (
                  <ListRow key={doc.id} selected={doc.id === selected?.id} onSelect={() => { setSelectedId(doc.id); setOpen(true); }}>
                    <span className="flex items-start gap-3">
                      <Icon aria-hidden="true" className="mt-0.5 size-4 shrink-0 text-muted-foreground" />
                      <span className="min-w-0 flex-1">
                        <span className="block truncate text-[13.5px] font-medium">{displayName(doc.filename)}</span>
                        <span className="block truncate text-[12.5px] text-muted-foreground">{summary(doc)}</span>
                        <span className="mt-1.5 flex flex-wrap items-center gap-1.5">
                          <Status tone={processing.tone}>{processing.label}</Status>
                          <Status tone={state.tone}>{state.label}</Status>
                        </span>
                      </span>
                      <span className="hidden shrink-0 text-[12px] text-muted-foreground tabular-nums sm:block">{when(doc.created_at)}</span>
                    </span>
                  </ListRow>
                );
              })}
            </ul>
          </div>
        }
        detail={selected ? <Inspector key={selected.id} doc={selected} /> : <EmptyNote>Select a document.</EmptyNote>}
      />
    </div>
  );
}
