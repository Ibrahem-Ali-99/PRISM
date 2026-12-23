"use client";

import { Fragment, useCallback, useEffect, useState } from "react";
import { RefreshCw, ShieldCheck } from "lucide-react";
import { Status } from "@/components/prism/Status";
import { EmptyNote } from "@/components/prism/Panel";
import { Button } from "@/components/ui/button";
import { Chips, Heading, StatStrip } from "@/components/workspace/layout";
import { Block, Notice } from "@/components/workspace/parts";
import { useInvoiceIndex } from "@/hooks/useInvoiceIndex";
import { api, ErpOperation } from "@/lib/api";
import { humanize, type Tone, when } from "@/lib/present";
import { SHOWCASE_MODE, writeControlProps } from "@/showcase/config";

type Connection = { odoo?: { reachable?: boolean; error?: string | null }; last_catalog_sync?: string | null; last_purchase_sync?: string | null };

const tone = (status: string): Tone =>
  status === "succeeded" ? "success" : status === "failed" ? "danger" : status === "processing" ? "info" : "warning";

// A record with attempts but no authorization is not "not yet": the send has already happened.
const unauthorizedSend = (op: ErpOperation) => !op.sync_authorized_at && op.attempts > 0;

/** The four points an operation passes on the way to a draft bill. */
function Progress({ operation }: { operation: ErpOperation }) {
  const steps = [
    { label: "Queued", done: true, detail: when(operation.created_at) },
    { label: "Authorized", done: Boolean(operation.sync_authorized_at), detail: operation.sync_authorized_at ? when(operation.sync_authorized_at) : unauthorizedSend(operation) ? "Not recorded" : "Not yet" },
    { label: "Sent", done: operation.attempts > 0, detail: `${operation.attempts} ${operation.attempts === 1 ? "attempt" : "attempts"}` },
    { label: "Confirmed", done: operation.status === "succeeded", detail: operation.erp_external_id ?? "No ERP id" },
  ];
  return (
    <ol className="grid grid-cols-2 gap-x-2 gap-y-2 @[640px]/main:grid-cols-4">
      {steps.map((step) => (
        <li key={step.label} className={`min-w-0 border-t-2 pt-1 ${step.done ? "border-success" : "border-border"}`}>
          <p className={`text-[12.5px] font-medium ${step.done ? "" : "text-muted-foreground"}`}>{step.label}<span className="sr-only">: {step.done ? "done" : "not done"}</span></p>
          {/* The ERP id wraps after its colons, so it is readable in full without hovering. */}
          <p className="text-[12px] [overflow-wrap:anywhere] text-muted-foreground">
            {step.label === "Confirmed" ? step.detail.split(/(?<=:)/).map((part) => <Fragment key={part}>{part}<wbr /></Fragment>) : step.detail}
          </p>
        </li>
      ))}
    </ol>
  );
}

export default function IntegrationsPage() {
  const [status, setStatus] = useState<Connection | null>(null);
  const [operations, setOperations] = useState<ErpOperation[] | null>(null);
  const [filter, setFilter] = useState("");
  const [message, setMessage] = useState<{ text: string; tone: "info" | "danger" } | null>(null);
  const invoices = useInvoiceIndex();

  const refresh = useCallback(async () => {
    const [connection, erp] = await Promise.all([api.integrationStatus(), api.erpOperations()]);
    setStatus(connection as Connection);
    setOperations(erp);
  }, []);

  useEffect(() => {
    refresh().catch(() => setMessage({ text: "Failed to load integration status.", tone: "danger" }));
  }, [refresh]);

  async function run(fn: () => Promise<unknown>, label: string) {
    setMessage({ text: `${label}…`, tone: "info" });
    try {
      await fn();
      await refresh();
      setMessage({ text: `${label} completed.`, tone: "info" });
    } catch {
      setMessage({ text: `${label} failed.`, tone: "danger" });
    }
  }

  const all = operations ?? [];
  const states = [...new Set(["pending", "processing", "succeeded", "failed", ...all.map((op) => op.status)])];
  const visible = all.filter((op) => !filter || op.status === filter);
  const reachable = status?.odoo?.reachable;
  const syncs = [
    { title: "Catalogue", note: "Suppliers and products", last: status?.last_catalog_sync, label: "Catalog sync", call: api.syncIntegrationCatalog },
    { title: "Purchase orders and receipts", note: "What was ordered and what arrived", last: status?.last_purchase_sync, label: "Purchase sync", call: api.syncIntegrationPurchases },
    { title: "Vendor bills", note: "Read back from Odoo", last: undefined, label: "Vendor bill read sync", call: api.syncIntegrationVendorBills },
  ];

  return (
    <div className="space-y-4">
      <Heading title="Integrations" description="The Odoo connection, what is read from it and what is written to it: draft vendor bills, plus email fields on the Odoo company, partner and users." />
      {message ? <Notice tone={message.tone}>{message.text}</Notice> : null}
      <Block
        title="Odoo"
        note={status?.odoo?.error ?? (SHOWCASE_MODE ? "Recorded values, not a live connection." : undefined)}
        actions={status ? <Status tone={reachable ? "success" : "danger"}>{`${reachable ? "Reachable" : "Unreachable"}${SHOWCASE_MODE ? " when recorded" : ""}`}</Status> : null}
      >
        <ul className="grid divide-y @[760px]/main:grid-cols-3 @[760px]/main:divide-x @[760px]/main:divide-y-0">
          {syncs.map((sync) => (
            <li key={sync.title} className="flex items-center justify-between gap-3 px-4 py-3">
              <div className="min-w-0">
                <p className="text-[13.5px] font-medium">{sync.title}</p>
                <p className="text-[12.5px] text-muted-foreground">{sync.note}{sync.last ? `. Last run ${sync.last}` : ""}</p>
              </div>
              <Button variant="outline" size="icon" aria-label={`Run ${sync.label.toLowerCase()}`} {...writeControlProps} onClick={() => run(sync.call, sync.label)}>
                <RefreshCw />
              </Button>
            </li>
          ))}
        </ul>
      </Block>
      <StatStrip
        label="ERP operations by status"
        items={states.map((state) => ({
          label: humanize(state),
          value: operations ? all.filter((op) => op.status === state).length : "–",
          tone: state === "failed" && all.some((op) => op.status === state) ? ("danger" as const) : undefined,
          active: filter === state,
          onClick: () => setFilter(filter === state ? "" : state),
        }))}
      />
      <Block
        title="Outbox"
        note="Each write is queued. The current code sends it only after a person authorizes it; older records may have no authorization on file."
        actions={<Chips label="Operation status" value={filter} onChange={setFilter} options={[{ value: "", label: "All", count: all.length }]} />}
      >
        {!operations ? <EmptyNote>Loading operations…</EmptyNote> : !visible.length ? <EmptyNote>No ERP operations.</EmptyNote> : null}
        <ul className="divide-y">
          {visible.map((op) => {
            const invoice = invoices[op.idempotency_key.split(":").pop() ?? ""];
            return (
              <li key={op.id} className="grid gap-3 px-4 py-3 @[900px]/main:grid-cols-[minmax(0,1fr)_minmax(0,1.6fr)_130px] @[900px]/main:items-center">
                <div className="min-w-0">
                  <p className="text-[13.5px] font-medium">{invoice ? `Draft bill for ${invoice.number}` : humanize(op.operation_type)}</p>
                  <p className="mb-1 truncate font-mono text-[11.5px] text-muted-foreground" title={op.idempotency_key}>{op.idempotency_key}</p>
                  <Status tone={tone(op.status)}>{humanize(op.status)}</Status>
                  {unauthorizedSend(op) ? <p className="mt-1 text-[12.5px] text-warning">No authorization on record for this send.</p> : null}
                  {op.last_error ? <p className="mt-1 text-[12.5px] break-words text-danger">{op.last_error}</p> : null}
                </div>
                <Progress operation={op} />
                <div className="@[900px]/main:text-right">
                  {!op.sync_authorized_at && op.status === "pending" ? (
                    <Button size="sm" {...writeControlProps} onClick={() => run(() => api.authorizeErpOperation(op.id), "Authorize sync")}><ShieldCheck /> Authorize</Button>
                  ) : null}
                  {op.sync_authorized_at && op.status !== "succeeded" ? (
                    <Button size="sm" variant="outline" {...writeControlProps} onClick={() => run(() => api.retryErpOperation(op.id), "Sync")}><RefreshCw /> Sync</Button>
                  ) : null}
                </div>
              </li>
            );
          })}
        </ul>
      </Block>
    </div>
  );
}
