"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { ArrowLeft } from "lucide-react";
import { Status } from "@/components/prism/Status";
import { EmptyNote } from "@/components/prism/Panel";
import { DocumentViewer } from "@/components/review/DocumentViewer";
import { Button } from "@/components/ui/button";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Heading } from "@/components/workspace/layout";
import { Block, Facts, Notice } from "@/components/workspace/parts";
import { useDocumentPreview } from "@/hooks/useDocumentPreview";
import { api, DocumentRow } from "@/lib/api";
import { displayName, fieldLabel, money, processingStatus, reasonText, reviewState, when } from "@/lib/present";
import { fieldValue, highlightsOf, payloadOf } from "@/lib/records";

export default function DocumentDetailClient() {
  const params = useParams<{ id: string }>();
  const [doc, setDoc] = useState<DocumentRow | null>(null);
  const [failed, setFailed] = useState(false);
  const [activeKey, setActiveKey] = useState<string | null>(null);
  useEffect(() => {
    api.document(params.id).then(setDoc).catch(() => setFailed(true));
  }, [params.id]);

  const previewUrl = useDocumentPreview(doc);

  if (failed) return <Notice tone="danger">This document could not be loaded.</Notice>;
  if (!doc) return <EmptyNote>Loading document…</EmptyNote>;

  const state = reviewState(doc);
  const processing = processingStatus(doc.status);
  const payload = payloadOf(doc);
  const fields = Object.keys(payload.fields ?? {});
  const lines = payload.line_items ?? [];

  return (
    <div className="space-y-4">
      <Link href="/documents" className="inline-flex items-center gap-1 text-[13px] text-muted-foreground hover:text-foreground">
        <ArrowLeft className="size-3.5" /> Documents
      </Link>
      <Heading
        title={displayName(doc.filename)}
        description={
          <span className="mt-1.5 flex flex-wrap gap-1.5">
            <Status tone={processing.tone}>{processing.label}</Status>
            <Status tone={state.tone}>{state.label}</Status>
            {doc.is_sample ? <Status tone="neutral">Synthetic sample</Status> : null}
          </span>
        }
        actions={<Button asChild><Link href={`/extraction-review/${doc.id}`}>Open extraction review</Link></Button>}
      />
      <div className="grid items-start gap-4 xl:grid-cols-[minmax(0,1.15fr)_minmax(0,1fr)]">
        <div className="flex h-[640px] flex-col max-sm:h-[440px] [&>section]:min-h-0 [&>section]:flex-1 [&>section>div:nth-child(2)]:max-h-none [&>section>div:nth-child(2)]:flex-1">
          <DocumentViewer url={previewUrl} isImage={doc.content_type.startsWith("image/")} highlights={highlightsOf(doc)} activeKey={activeKey} onSelect={setActiveKey} />
        </div>
        <div className="min-w-0 space-y-4">
          {state.reasons.length || payload.processing_error ? (
            <Block title="Why this needs attention">
              <ul className="list-disc space-y-1 py-3 pr-4 pl-9 text-[13px]">
                {payload.processing_error ? <li>{payload.processing_error}</li> : null}
                {state.reasons.map((reason) => <li key={reason}>{reasonText(reason)}</li>)}
              </ul>
            </Block>
          ) : null}
          <Block title="Extracted values">
            {fields.length ? (
              <div className="px-4 py-1">
                <Facts rows={fields.map((key) => [fieldLabel(key), fieldValue(doc, key) || "—"])} />
              </div>
            ) : (
              <EmptyNote>Nothing has been extracted from this document.</EmptyNote>
            )}
          </Block>
          {lines.length ? (
            <Block title={`Line items (${lines.length})`}>
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead className="pl-4">Description</TableHead>
                    <TableHead className="text-right">Qty</TableHead>
                    <TableHead className="text-right">Unit price</TableHead>
                    <TableHead className="pr-4 text-right">Total</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {lines.map((line, index) => (
                    <TableRow key={index}>
                      <TableCell className="pl-4 whitespace-normal">{[line.sku, line.description].filter(Boolean).join(" ") || "—"}</TableCell>
                      <TableCell className="text-right tabular-nums">{line.qty ?? line.quantity ?? "—"}</TableCell>
                      <TableCell className="text-right tabular-nums">{money(line.unit_price)}</TableCell>
                      <TableCell className="pr-4 text-right tabular-nums">{money(line.line_total)}</TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </Block>
          ) : null}
          <Block title="File record">
            <div className="px-4 py-1">
              <Facts
                rows={[
                  ["Filename", doc.filename],
                  ["Received", when(doc.created_at)],
                  ["Type", doc.content_type],
                  ["Size", `${doc.byte_size.toLocaleString()} bytes`],
                  ["SHA-256", <span key="hash" className="font-mono text-[12px] break-all">{doc.content_sha256}</span>],
                ]}
              />
            </div>
          </Block>
          <details className="rounded-lg border bg-card">
            <summary className="cursor-pointer px-4 py-2.5 text-[14px] font-semibold">Raw review payload</summary>
            <pre className="max-h-96 overflow-auto border-t p-4 font-mono text-[12px] whitespace-pre-wrap break-all">
              {JSON.stringify(doc.review_payload ?? { note: "No review payload yet." }, null, 2)}
            </pre>
          </details>
        </div>
      </div>
    </div>
  );
}
