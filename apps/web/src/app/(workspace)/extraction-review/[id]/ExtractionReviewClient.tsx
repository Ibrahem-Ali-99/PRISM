"use client";

import Link from "next/link";
import { Suspense, useCallback, useEffect, useMemo, useState } from "react";
import { useParams, useSearchParams } from "next/navigation";
import { AlertTriangle, Check, ChevronLeft, ChevronRight, CircleCheck, CircleDashed, CircleX } from "lucide-react";
import { ValueChecks } from "@/components/review/ValueChecks";
import { Status } from "@/components/prism/Status";
import { EmptyNote } from "@/components/prism/Panel";
import { DocumentViewer } from "@/components/review/DocumentViewer";
import { FieldsPanel } from "@/components/review/FieldsPanel";
import { LinesPanel } from "@/components/review/LinesPanel";
import { MatchingPanel } from "@/components/review/MatchingPanel";
import type { EntityMatching, Highlight, ReviewField, ReviewLineItem, ReviewPayload } from "@/components/review/types";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useDocumentPreview } from "@/hooks/useDocumentPreview";
import { api, DocumentRow, ReconciliationWorkspace } from "@/lib/api";
import { displayName, fieldLabel, humanize, money, processingStatus, reasonText, reviewState, Tone, when } from "@/lib/present";
import { SHOWCASE_MODE, writeControlProps } from "@/showcase/config";

const PANELS = [
  ["fields", "Fields"],
  ["lines", "Line items"],
  ["matching", "Entity match"],
  ["history", "History"],
] as const;

type Step = { name: string; detail: string; tone: Tone };
type AuditEvent = Awaited<ReturnType<typeof api.audit>>[number];

const STEP_ICON = { success: CircleCheck, warning: AlertTriangle, danger: CircleX, info: Check, neutral: CircleDashed };
const STEP_COLOR = { success: "text-success", warning: "text-warning", danger: "text-danger", info: "text-brand", neutral: "text-muted-foreground" };

/** Where the document stands on the way to an ERP draft bill. */
function Readiness({ steps }: { steps: Step[] }) {
  return (
    <Card className="gap-0 overflow-hidden py-0 shadow-xs">
      <ol aria-label="Readiness" className="grid grid-cols-2 gap-px bg-border md:grid-cols-4">
        {steps.map((step) => {
          const Icon = STEP_ICON[step.tone];
          return (
            <li key={step.name} className="flex items-center gap-3 bg-card px-4 py-3">
              <Icon className={`size-5 shrink-0 ${STEP_COLOR[step.tone]}`} aria-hidden="true" />
              <span className="min-w-0">
                <span className="block text-sm font-semibold">{step.name}</span>
                <span className="block text-[13px] text-muted-foreground">{step.detail}</span>
              </span>
            </li>
          );
        })}
      </ol>
    </Card>
  );
}

function ExtractionReviewInner() {
  const params = useParams<{ id: string }>();
  const requested = useSearchParams().get("panel");
  const [doc, setDoc] = useState<DocumentRow | null>(null);
  const [fields, setFields] = useState<Record<string, ReviewField>>({});
  const [original, setOriginal] = useState<Record<string, ReviewField>>({});
  const [lines, setLines] = useState<ReviewLineItem[]>([]);
  const [matching, setMatching] = useState<EntityMatching | null>(null);
  const [panel, setPanel] = useState(PANELS.some(([id]) => id === requested) ? requested! : "fields");
  const [activeKey, setActiveKey] = useState<string | null>(null);
  const [versions, setVersions] = useState<{ version: number; extraction_method: string }[]>([]);
  const [siblings, setSiblings] = useState<DocumentRow[]>([]);
  const [recon, setRecon] = useState<ReconciliationWorkspace | null>(null);
  const [approval, setApproval] = useState<string | null>(null);
  const [events, setEvents] = useState<AuditEvent[]>([]);
  const [notice, setNotice] = useState<{ tone: Tone; text: string } | null>(null);
  const [loadError, setLoadError] = useState("");

  useEffect(() => {
    api
      .document(params.id)
      .then((loaded) => {
        const payload = (loaded.review_payload ?? {}) as ReviewPayload;
        setDoc(loaded);
        setFields(payload.fields ?? {});
        setOriginal(payload.fields ?? {});
        setLines(payload.line_items ?? []);
        setMatching(payload.entity_matching ?? null);
      })
      .catch(() => setLoadError("This document could not be loaded."));
    // Everything below adds context; the page works without any of it.
    api.documentExtractions(params.id).then(setVersions, () => undefined);
    api.documents().then((result) => setSiblings(result.items), () => undefined);
    api.audit().then((all) => setEvents(all.filter((event) => event.resource_id === params.id)), () => undefined);
    api.reconciliationWorkspace(params.id).then(
      async (workspace) => {
        setRecon(workspace);
        const list = await api.listApprovals().catch(() => null);
        setApproval(list?.items.find((row) => row.supplier_invoice_id === workspace.invoice?.id)?.status ?? null);
      },
      () => undefined,
    );
  }, [params.id]);

  const previewUrl = useDocumentPreview(doc);
  const highlights = useMemo<Highlight[]>(
    () =>
      Object.entries(fields).flatMap(([key, field]) =>
        field.source?.bbox ? [{ key, label: fieldLabel(key), page: field.source.page ?? 1, bbox: field.source.bbox }] : [],
      ),
    [fields],
  );
  const selectHighlight = useCallback((key: string) => {
    setPanel("fields");
    setActiveKey(key);
    requestAnimationFrame(() => document.getElementById(`field-${key}`)?.focus());
  }, []);

  if (loadError) return <p role="alert" className="text-danger">{loadError}</p>;
  if (!doc) return <EmptyNote>Loading document…</EmptyNote>;

  const payload = (doc.review_payload ?? {}) as ReviewPayload;
  const processing = processingStatus(doc.status);
  const review = reviewState(doc);
  const outcome = recon?.latest_run?.outcome;
  const supplier = matching?.supplier;
  const synthetic = doc.is_sample || /synthetic/i.test(doc.filename);
  const handWritten = !!payload.source && payload.source !== "extraction_pipeline";
  const fieldCount = Object.keys(original).length;
  const position = siblings.findIndex((item) => item.id === doc.id);

  const steps: Step[] = [
    {
      name: "Extraction",
      detail: fieldCount ? `${fieldCount} fields, ${lines.length} line${lines.length === 1 ? "" : "s"}` : processing.label,
      tone: doc.status === "failed" ? "danger" : !fieldCount ? "neutral" : review.tone === "success" ? "success" : review.tone,
    },
    {
      name: "Supplier match",
      detail: supplier ? humanize(supplier.status ?? "unmatched") : "Not run",
      tone: !supplier ? "neutral" : supplier.status === "confident" || supplier.status === "manual" ? "success" : "warning",
    },
    {
      name: "Reconciliation",
      detail: outcome ? `${humanize(outcome)}${SHOWCASE_MODE ? ", recorded before the fixes" : ""}` : "Not reconciled",
      tone: !outcome ? "neutral" : outcome === "blocked" ? "danger" : outcome === "warning" || SHOWCASE_MODE ? "info" : "success",
    },
    {
      name: "Approval",
      detail: approval ? humanize(approval) : "Not submitted",
      tone: !approval ? "neutral" : approval === "approved" ? (SHOWCASE_MODE ? "info" : "success") : "warning",
    },
  ];

  const save = () =>
    api
      .saveReview(doc.id, { fields, line_items: lines, notes: "Reviewer correction saved" })
      .then(
        () => {
          setOriginal(fields);
          setNotice({ tone: "success", text: "Corrections saved." });
        },
        () => setNotice({ tone: "danger", text: "Save failed. Your edits are still on screen." }),
      );

  const sibling = (offset: number, label: string, Icon: typeof ChevronLeft) => {
    const target = position >= 0 ? siblings[position + offset] : undefined;
    return target ? (
      <Button asChild variant="outline" size="icon" className="size-8">
        <Link href={`/extraction-review/${target.id}`} aria-label={`${label}: ${displayName(target.filename)}`}>
          <Icon />
        </Link>
      </Button>
    ) : (
      <Button variant="outline" size="icon" className="size-8" disabled aria-label={label}>
        <Icon />
      </Button>
    );
  };

  return (
    <div className="flex flex-col gap-3 lg:gap-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h1 className="break-words text-2xl font-semibold tracking-tight">{displayName(doc.filename)}</h1>
          <p className="mt-0.5 text-[13.5px] text-muted-foreground">
            {fields.vendor?.value ?? "Supplier not found"}
            {fields.invoice_number?.value ? <> · <span className="font-mono">{fields.invoice_number.value}</span></> : null}
            {fields.total_due?.value ? <> · {money(fields.total_due.value)} {fields.currency?.value}</> : null}
          </p>
          <div className="mt-2 flex flex-wrap gap-1.5">
            <Status tone={processing.tone}>{processing.label}</Status>
            <Status tone={review.tone}>{review.label}</Status>
            {synthetic ? <Status tone="neutral">Synthetic</Status> : null}
            {payload.corrected ? <Status tone="info">Corrected by a reviewer</Status> : null}
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {sibling(-1, "Previous document", ChevronLeft)}
          {sibling(1, "Next document", ChevronRight)}
          <Button
            variant="outline"
            size="sm"
            onClick={() =>
              api.runEntityMatching(doc.id).then(
                (result) => setMatching(result as EntityMatching),
                () => setNotice({ tone: "danger", text: "Entity matching failed." }),
              )
            }
            {...writeControlProps}
          >
            Run entity matching
          </Button>
          {!doc.is_sample ? (
            <Button
              variant="outline"
              size="sm"
              onClick={() =>
                api.reprocess(doc.id).then(
                  () => setNotice({ tone: "success", text: "Reprocessing queued." }),
                  () => setNotice({ tone: "danger", text: "Reprocess failed." }),
                )
              }
              {...writeControlProps}
            >
              Reprocess
            </Button>
          ) : null}
          <Button size="sm" variant={SHOWCASE_MODE ? "outline" : "default"} onClick={save} {...writeControlProps}>
            Save corrections
          </Button>
        </div>
      </div>

      <div aria-live="polite" className="empty:hidden">{notice ? <Status tone={notice.tone}>{notice.text}</Status> : null}</div>

      <Readiness steps={steps} />

      {payload.processing_error || review.reasons.length ? (
        <div className="flex gap-3 rounded-lg border border-warning/30 bg-warning-soft px-4 py-2.5 text-[13.5px]">
          <AlertTriangle className="mt-0.5 size-4 shrink-0 text-warning" aria-hidden="true" />
          <div>
            <p className="font-semibold text-warning">Resolve before this can be approved</p>
            <ul className="mt-0.5 flex flex-wrap gap-x-5">
              {payload.processing_error ? <li>{payload.processing_error}</li> : null}
              {review.reasons.map((reason) => <li key={reason}>{reasonText(reason)}</li>)}
            </ul>
          </div>
        </div>
      ) : null}

      <div data-review-panes className="grid gap-3 lg:gap-4 xl:h-[max(600px,calc(100vh-318px))] xl:grid-cols-[minmax(0,1.05fr)_minmax(0,0.95fr)]">
        <DocumentViewer
          url={previewUrl}
          isImage={doc.content_type.startsWith("image/")}
          highlights={highlights}
          activeKey={activeKey}
          onSelect={selectHighlight}
        />
        <div className="flex min-h-0 min-w-0 flex-col gap-3 lg:gap-4 xl:overflow-y-auto">
        <Card className="min-h-0 min-w-0 shrink-0 gap-0 overflow-hidden py-0 shadow-xs">
        <Tabs value={panel} onValueChange={setPanel} className="min-w-0 gap-0">
          <TabsList variant="line" className="h-11 w-full justify-start gap-1 overflow-x-auto border-b px-2">
            {PANELS.map(([id, label]) => (
              <TabsTrigger key={id} value={id} className="flex-none px-3 text-[13.5px]">
                {label}
                {id === "lines" && lines.length ? <span className="font-mono text-[12px] text-muted-foreground">{lines.length}</span> : null}
              </TabsTrigger>
            ))}
          </TabsList>
          <div>
            <TabsContent value="fields">
              <FieldsPanel
                fields={fields}
                original={original}
                reasons={review.reasons}
                readOnly={SHOWCASE_MODE}
                activeKey={activeKey}
                setActiveKey={setActiveKey}
                onChange={(key, value) => setFields((previous) => ({ ...previous, [key]: { ...previous[key], value } }))}
              />
            </TabsContent>
            <TabsContent value="lines">
              <LinesPanel
                lines={lines}
                subtotal={fields.subtotal?.value}
                readOnly={SHOWCASE_MODE}
                onChange={(index, patch) => setLines((previous) => previous.map((row, i) => (i === index ? { ...row, ...patch } : row)))}
              />
            </TabsContent>
            <TabsContent value="matching">
              <MatchingPanel matching={matching} />
            </TabsContent>
            <TabsContent value="history">
              <ol className="divide-y text-[13.5px]">
                <li className="px-4 py-2.5">
                  Received <span className="block text-[12.5px] text-muted-foreground">{when(doc.created_at)}</span>
                </li>
                {events.map((event) => (
                  <li key={event.id} className="px-4 py-2.5">
                    {humanize(event.action.replace(".", " "))}
                    <span className="block text-[12.5px] text-muted-foreground">{when(event.created_at)}</span>
                  </li>
                ))}
                {versions.map((version) => (
                  <li key={version.version} className="px-4 py-2.5">
                    Extraction version {version.version}
                    <span className="block text-[12.5px] text-muted-foreground">
                      {humanize(version.extraction_method)}
                      {payload.processing?.providers_used?.length ? `, read with ${payload.processing.providers_used.join(", ")}` : ""}
                    </span>
                  </li>
                ))}
                {payload.history?.map((entry, index) => (
                  <li key={index} className="px-4 py-2.5">
                    {humanize(entry.kind ?? "change")}
                    <span className="block text-[12.5px] text-muted-foreground">{entry.notes}</span>
                  </li>
                ))}
              </ol>
              {!events.length && !versions.length ? <EmptyNote>No further processing history was recorded.</EmptyNote> : null}
            </TabsContent>
          </div>
        </Tabs>
        </Card>
        <ValueChecks fields={fields} lines={lines} supplier={supplier} />
        </div>
      </div>
      {handWritten ? (
        <p className="text-[13px] text-muted-foreground">
          Hand-written demonstration record: its values and confidence scores were not produced by the extraction pipeline.
        </p>
      ) : null}
    </div>
  );
}

export default function ExtractionReviewClient() {
  const params = useParams<{ id: string }>();
  return (
    <Suspense fallback={<EmptyNote>Loading document…</EmptyNote>}>
      {/* Keyed so that moving between documents never shows the previous one's values. */}
      <ExtractionReviewInner key={params.id} />
    </Suspense>
  );
}
