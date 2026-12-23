"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { ArrowRight, RefreshCw } from "lucide-react";
import { Status } from "@/components/prism/Status";
import { EmptyNote } from "@/components/prism/Panel";
import { Button } from "@/components/ui/button";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Heading } from "@/components/workspace/layout";
import { Block, Facts, ListRow, Notice } from "@/components/workspace/parts";
import { api, ApiError, DocumentRow, ReconciliationRun, ReconciliationWorkspace } from "@/lib/api";
import { displayName, humanize, money, type Tone, when } from "@/lib/present";
import { fieldValue, payloadOf } from "@/lib/records";
import { isShowcaseClient, writeControlProps } from "@/showcase/config";

type LineResult = Record<string, string | number | undefined>;
type PurchaseOrder = { name?: string; currency?: string; lines?: Record<string, string>[] };
type Receipt = { name?: string; lines?: { received_qty?: string; returned_qty?: string }[] };

const outcomeTone = (outcome: string): Tone =>
  outcome === "passed" ? "success" : outcome === "warning" || outcome === "manual_review" ? "warning" : "danger";

const quantity = (value: unknown) => (value === undefined || value === null || value === "" ? "—" : String(Number(value)));

const UNAVAILABLE: Record<string, string> = {
  invoice_not_materialized: "No supplier invoice exists for this document yet. Run entity matching on the review screen first.",
};

function reasonFrom(error: unknown): string {
  try {
    const detail = String(JSON.parse((error as ApiError).message).detail);
    return UNAVAILABLE[detail] ?? `${humanize(detail)}.`;
  } catch {
    return "The reconciliation view for this document could not be loaded.";
  }
}

/** Ordered, received and invoiced quantities on one shared scale. */
function QuantityBars({ line }: { line: LineResult }) {
  const bars = [
    { label: "Ordered", value: line.ordered_qty, color: "bg-(--chart-5)" },
    { label: "Received", value: line.received_qty, color: "bg-(--chart-2)" },
    { label: "Invoiced", value: line.invoiced_qty, color: "bg-(--chart-1)" },
  ];
  const max = Math.max(1, ...bars.map((bar) => Number(bar.value ?? 0)));
  return (
    <dl className="space-y-1">
      {bars.map((bar) => (
        <div key={bar.label} className="grid grid-cols-[64px_1fr_52px] items-center gap-2 text-[12.5px]">
          <dt className="text-muted-foreground">{bar.label}</dt>
          <dd aria-hidden="true" className="h-2 rounded-full bg-muted">
            <div className={`h-2 rounded-full ${bar.color}`} style={{ width: `${(Number(bar.value ?? 0) / max) * 100}%` }} />
          </dd>
          <dd className="text-right font-medium tabular-nums">{quantity(bar.value)}</dd>
        </div>
      ))}
    </dl>
  );
}

function Lines({ results, document }: { results: LineResult[]; document: DocumentRow | undefined }) {
  const extracted = payloadOf(document).line_items ?? [];
  return (
    <ul className="divide-y">
      {results.map((line) => {
        const index = Number(line.line_index);
        const item = extracted[index];
        const invoicePrice = line.unit_price_invoice;
        const orderPrice = line.unit_price_po;
        const difference = orderPrice === undefined || orderPrice === null ? null : Number(invoicePrice) - Number(orderPrice);
        const outcome = String(line.outcome ?? "");
        return (
          <li key={index} className="grid gap-3 px-4 py-3 @[760px]/main:grid-cols-[minmax(0,1fr)_minmax(0,1.3fr)_minmax(0,1fr)]">
            <div className="min-w-0">
              <p className="text-[13.5px] font-medium break-words">{[item?.sku, item?.description].filter(Boolean).join(" ") || `Invoice line ${index + 1}`}</p>
              <p className="mb-1 text-[12px] text-muted-foreground">Line {index + 1}</p>
              <Status tone={outcomeTone(outcome)}>{humanize(outcome)}</Status>
            </div>
            <QuantityBars line={line} />
            <Facts
              rows={[
                ["Invoice price", money(invoicePrice)],
                ["PO price", money(orderPrice)],
                ["Difference", difference === null ? "—" : difference === 0 ? "None" : `${difference > 0 ? "+" : ""}${money(difference)}`],
                ["Billed before", quantity(line.previously_invoiced_qty)],
                ["Remaining", quantity(line.remaining_qty)],
              ]}
            />
          </li>
        );
      })}
    </ul>
  );
}

function Stage({ title, value, detail }: { title: string; value: string; detail: React.ReactNode }) {
  return (
    <div className="min-w-0 rounded-lg border bg-card p-4 shadow-(--shadow)">
      <p className="text-[12.5px] text-muted-foreground">{title}</p>
      <p className="truncate text-[18px] font-semibold tabular-nums">{value}</p>
      <div className="text-[12.5px] text-muted-foreground">{detail}</div>
    </div>
  );
}

function Match({ workspace, document }: { workspace: ReconciliationWorkspace; document: DocumentRow | undefined }) {
  const { invoice, latest_run: run, tolerance_policy: policy } = workspace;
  const po = workspace.purchase_order as PurchaseOrder | null;
  const receipts = workspace.goods_receipts as Receipt[];
  const ordered = (po?.lines ?? []).reduce((sum, line) => sum + Number(line.ordered_qty) * Number(line.unit_price), 0);
  const received = receipts
    .flatMap((receipt) => receipt.lines ?? [])
    .reduce((sum, line) => sum + Number(line.received_qty ?? 0) - Number(line.returned_qty ?? 0), 0);
  const results = (run?.result_payload?.line_results as LineResult[] | undefined) ?? [];
  const arrow = <ArrowRight aria-hidden="true" className="mx-auto size-4 self-center text-muted-foreground max-[900px]:rotate-90" />;
  return (
    <>
      <div className="grid gap-2 @[760px]/main:grid-cols-[1fr_auto_1fr_auto_1fr]">
        <Stage
          title="Supplier invoice"
          value={`${money(invoice.grand_total)} ${invoice.currency}`}
          detail={<><span className="font-mono">{invoice.number}</span><br />{money(invoice.subtotal)} plus {money(invoice.tax_total)} tax</>}
        />
        {arrow}
        <Stage
          title="Purchase order"
          value={po ? String(po.name) : "Not linked"}
          detail={po ? <>{po.lines?.length ?? 0} lines, {money(ordered)} ordered before tax</> : "No purchase order was found for this invoice."}
        />
        {arrow}
        <Stage
          title="Goods receipts"
          value={receipts.length ? receipts.map((receipt) => receipt.name).join(", ") : "None"}
          detail={receipts.length ? `${received} units received, net of returns` : "Nothing has been received against this order."}
        />
      </div>
      <Block
        title="Line comparison"
        note={run ? `Run finished ${when(run.finished_at ?? run.created_at)}${run.duration_ms === null ? "" : ` in ${run.duration_ms} ms`}` : "Not reconciled yet"}
      >
        {results.length ? <Lines results={results} document={document} /> : <EmptyNote>Run reconciliation to populate line-level results.</EmptyNote>}
      </Block>
      <details className="rounded-lg border bg-card">
        <summary className="cursor-pointer px-4 py-2.5 text-[14px] font-semibold">Tolerance policy, version {policy.version}</summary>
        <div className="border-t px-4 py-1">
          <Facts rows={Object.entries(policy.config).map(([key, value]) => [humanize(key.replace("_pct_", "_percent_").replace("_abs_", "_absolute_")), String(value)])} />
        </div>
      </details>
    </>
  );
}

export default function ReconciliationPage() {
  const [docs, setDocs] = useState<DocumentRow[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [workspace, setWorkspace] = useState<ReconciliationWorkspace | null>(null);
  const [unavailable, setUnavailable] = useState("");
  const [message, setMessage] = useState<{ text: string; tone: "info" | "danger" } | null>(null);

  const loadDocs = useCallback(async () => {
    const res = await api.documents({ status: "ready" });
    setDocs(res.items.filter((doc) => doc.status === "ready"));
  }, []);

  useEffect(() => {
    loadDocs().catch(() => setMessage({ text: "Failed to load documents.", tone: "danger" }));
  }, [loadDocs]);

  // Open on a document that has a reconciliation behind it, if the list holds one near the top.
  useEffect(() => {
    if (selectedId || !docs.length) return;
    let live = true;
    (async () => {
      for (const doc of docs.slice(0, 8)) {
        const found = await api.reconciliationWorkspace(doc.id).then((value) => value.latest_run, () => null);
        if (found) return live && setSelectedId(doc.id);
      }
      if (live) setSelectedId(docs[0].id);
    })();
    return () => {
      live = false;
    };
  }, [docs, selectedId]);

  useEffect(() => {
    if (!selectedId) return;
    let live = true;
    setWorkspace(null);
    setUnavailable("");
    setMessage(null);
    api.reconciliationWorkspace(selectedId).then(
      (value) => live && setWorkspace(value),
      (error) => live && setUnavailable(reasonFrom(error)),
    );
    return () => {
      live = false;
    };
  }, [selectedId]);

  const info = (text: string) => setMessage({ text, tone: "info" });
  const fail = (text: string) => setMessage({ text, tone: "danger" });

  async function runReconciliation() {
    if (!selectedId) return;
    info("Running reconciliation…");
    try {
      const run: ReconciliationRun = await api.runReconciliation(selectedId);
      setWorkspace(await api.reconciliationWorkspace(selectedId));
      info(`Reconciliation ${run.outcome ?? run.status} (${run.duration_ms ?? "—"} ms)`);
    } catch {
      fail("Reconciliation failed. Check that entity matching and the purchase order sync are complete.");
    }
  }

  async function syncPurchases() {
    info("Syncing purchase data from Odoo…");
    try {
      const run = await api.syncOdooPurchases();
      info(`Purchase sync ${run.status}: ${run.records_upserted} upserted / ${run.records_seen} seen`);
    } catch {
      fail("Purchase sync failed.");
    }
  }

  async function submitApproval() {
    const runId = workspace?.latest_run?.id;
    if (!runId) return;
    info("Submitting for approval…");
    try {
      const res = await api.submitApproval(runId);
      info(`Approval submitted: ${res.id}`);
    } catch {
      fail("Submit for approval failed. It needs a passed or warning reconciliation.");
    }
  }

  const selected = docs.find((doc) => doc.id === selectedId);
  const outcome = workspace?.latest_run?.outcome ?? workspace?.latest_run?.status;
  const label = (doc: DocumentRow) => {
    const number = fieldValue(doc, "invoice_number");
    return /[a-z0-9]/i.test(number) ? number : displayName(doc.filename);
  };

  return (
    <div className="space-y-4">
      <Heading
        title="Reconciliation"
        description="Three-way match: what was invoiced against what was ordered and what arrived."
        actions={
          <Button variant="outline" {...writeControlProps} onClick={syncPurchases}>
            <RefreshCw /> Sync purchase orders and receipts
          </Button>
        }
      />
      {message ? <Notice tone={message.tone}>{message.text}</Notice> : null}
      <div className="xl:hidden">
        <Select value={selectedId ?? ""} onValueChange={setSelectedId}>
          <SelectTrigger className="w-full bg-card" aria-label="Choose invoice"><SelectValue placeholder="Choose an invoice" /></SelectTrigger>
          <SelectContent>
            {docs.map((doc) => <SelectItem key={doc.id} value={doc.id}>{label(doc)}</SelectItem>)}
          </SelectContent>
        </Select>
      </div>
      <div className="grid items-start gap-4 xl:grid-cols-[250px_minmax(0,1fr)]">
        <Block title="Processed documents" className="hidden xl:flex">
          <ul className="max-h-[calc(100vh-180px)] divide-y overflow-y-auto">
            {docs.map((doc) => (
              <ListRow key={doc.id} selected={doc.id === selectedId} onSelect={() => setSelectedId(doc.id)}>
                <span className="block truncate text-[13px] font-medium">{label(doc)}</span>
                <span className="block truncate text-[12px] text-muted-foreground">{fieldValue(doc, "vendor") || displayName(doc.filename)}</span>
              </ListRow>
            ))}
          </ul>
        </Block>
        <div className="min-w-0 space-y-3">
          {selected ? (
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border bg-card px-4 py-3 shadow-(--shadow)">
              <div className="min-w-0">
                <div className="flex flex-wrap items-center gap-2">
                  <h2 className="text-[16px] font-semibold break-all">{label(selected)}</h2>
                  {workspace ? <Status tone={outcome ? outcomeTone(outcome) : "neutral"}>{outcome ? humanize(outcome) : "Not reconciled"}</Status> : null}
                </div>
                <Link href={`/extraction-review/${selected.id}`} className="text-[12.5px] text-brand hover:underline">Open extraction review</Link>
              </div>
              <div className="flex flex-wrap gap-2">
                <Button variant="outline" {...writeControlProps} onClick={runReconciliation}>Run reconciliation</Button>
                <Button {...writeControlProps} onClick={submitApproval}>Submit for approval</Button>
              </div>
            </div>
          ) : null}
          {workspace && isShowcaseClient() && workspace.latest_run ? (
            <Notice tone="warning">This outcome was recorded before the reconciliation fixes. It does not show how the current code would decide.</Notice>
          ) : null}
          {unavailable ? <div className="rounded-lg border bg-card"><EmptyNote>{unavailable}</EmptyNote></div> : null}
          {!workspace && !unavailable ? <EmptyNote>Loading reconciliation…</EmptyNote> : null}
          {workspace ? <Match workspace={workspace} document={selected} /> : null}
        </div>
      </div>
    </div>
  );
}
