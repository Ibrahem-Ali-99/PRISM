"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Check, CircleDashed, X } from "lucide-react";
import { Status } from "@/components/prism/Status";
import { EmptyNote } from "@/components/prism/Panel";
import { Button } from "@/components/ui/button";
import { Chips, Heading, SplitView, StatStrip } from "@/components/workspace/layout";
import { ListRow, Notice } from "@/components/workspace/parts";
import { useInvoiceIndex, type InvoiceRef } from "@/hooks/useInvoiceIndex";
import { api, ApprovalRow, ErpOperation } from "@/lib/api";
import { humanize, money, type Tone, when } from "@/lib/present";

const tone = (status: string): Tone =>
  status === "approved" ? "success" : status === "pending" ? "warning" : status === "rejected" ? "danger" : "neutral";

const short = (id: string) => <span className="font-mono" title={id}>{id.slice(0, 8)}</span>;

const name = (row: ApprovalRow, invoice: InvoiceRef | undefined) => invoice?.number ?? `Invoice ${row.supplier_invoice_id.slice(0, 8)}`;

function Step({ state, title, children }: { state: "done" | "stopped" | "waiting"; title: string; children: React.ReactNode }) {
  const Icon = state === "done" ? Check : state === "stopped" ? X : CircleDashed;
  const color = state === "done" ? "border-success/30 bg-success-soft text-success" : state === "stopped" ? "border-danger/30 bg-danger-soft text-danger" : "bg-muted text-muted-foreground";
  return (
    <li className="relative flex gap-3 pb-4 last:pb-0 [&:not(:last-child)]:before:absolute [&:not(:last-child)]:before:top-6 [&:not(:last-child)]:before:bottom-0 [&:not(:last-child)]:before:left-3 [&:not(:last-child)]:before:w-px [&:not(:last-child)]:before:bg-border">
      <span className={`flex size-6 shrink-0 items-center justify-center rounded-full border ${color}`}><Icon aria-hidden="true" className="size-3.5" /></span>
      <div className="min-w-0 text-[13px]">
        <p className="font-semibold">{title}</p>
        <div className="text-muted-foreground">{children}</div>
      </div>
    </li>
  );
}

function Detail({ row, invoice, operation }: { row: ApprovalRow; invoice: InvoiceRef | undefined; operation: ErpOperation | undefined }) {
  return (
    <div className="space-y-4 p-4">
      <div>
        <Status tone={tone(row.status)}>{humanize(row.status)}</Status>
        <h2 className="mt-1.5 text-[16px] font-semibold break-all">{name(row, invoice)}</h2>
        <p className="text-[13px] text-muted-foreground">
          {invoice ? `${money(invoice.total)} ${invoice.currency}` : "The invoice is not linked to a listed document."}
        </p>
      </div>
      <ol>
        <Step state="done" title="Reconciliation">Run {short(row.reconciliation_run_id)} was submitted for approval.</Step>
        <Step state="done" title="Submitted by a reviewer">{when(row.submitted_at)}, user {short(row.reviewer_user_id)}</Step>
        <Step state={row.status === "approved" ? "done" : row.decided_at || row.status !== "pending" ? "stopped" : "waiting"} title={row.status === "pending" ? "Awaiting a decision" : humanize(row.status)}>
          {row.decided_at ? when(row.decided_at) : "No decision recorded"}
          {row.approver_user_id ? <>, user {short(row.approver_user_id)}</> : null}
          {row.approver_user_id && row.approver_user_id !== row.reviewer_user_id ? <p>A different person from the reviewer.</p> : null}
        </Step>
        <Step state={operation?.status === "succeeded" ? "done" : "waiting"} title="Draft bill in Odoo">
          {operation ? (
            <>{humanize(operation.status)}{operation.erp_external_id ? <>, <span className="font-mono">{operation.erp_external_id}</span></> : null}</>
          ) : (
            "No ERP operation is recorded for this invoice."
          )}
        </Step>
      </ol>
      <div className="flex flex-wrap gap-2 border-t pt-3">
        <Button asChild size="sm" variant="outline"><Link href="/reconciliation">Open reconciliation</Link></Button>
        {operation ? <Button asChild size="sm" variant="outline"><Link href="/integrations">Open ERP operations</Link></Button> : null}
      </div>
    </div>
  );
}

export default function ApprovalsPage() {
  const [items, setItems] = useState<ApprovalRow[] | null>(null);
  const [operations, setOperations] = useState<ErpOperation[]>([]);
  const [error, setError] = useState("");
  const [status, setStatus] = useState("");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [open, setOpen] = useState(false);
  const invoices = useInvoiceIndex();

  useEffect(() => {
    api.listApprovals().then((res) => setItems(res.items)).catch(() => setError("Unable to load approval queue."));
    api.erpOperations().then(setOperations).catch(() => undefined); // The timeline then reports no operation.
  }, []);

  const all = items ?? [];
  const statuses = [...new Set(["pending", "approved", ...all.map((row) => row.status)])];
  const visible = all.filter((row) => !status || row.status === status).sort((a, b) => b.submitted_at.localeCompare(a.submitted_at));
  const selected = visible.find((row) => row.id === selectedId) ?? visible[0];
  const operationFor = (row: ApprovalRow) =>
    row.status === "approved" ? operations.find((op) => op.idempotency_key.endsWith(row.supplier_invoice_id)) : undefined;

  return (
    <div className="space-y-4">
      <Heading title="Approvals" description="Sign-off on reconciled invoices before anything can be written to the ERP." />
      {error ? <Notice tone="danger">{error}</Notice> : null}
      <StatStrip
        label="Approval requests by status"
        items={statuses.map((value) => ({
          label: humanize(value),
          value: items ? all.filter((row) => row.status === value).length : "–",
          tone: value === "pending" && all.some((row) => row.status === value) ? ("warning" as const) : undefined,
          active: status === value,
          onClick: () => setStatus(status === value ? "" : value),
        }))}
      />
      <Chips label="Status" value={status} onChange={setStatus} options={[{ value: "", label: "All requests", count: all.length }, ...statuses.map((value) => ({ value, label: humanize(value) }))]} />
      <SplitView
        title="Approval request"
        open={open}
        onOpenChange={setOpen}
        list={
          <div className="overflow-hidden rounded-lg border bg-card shadow-(--shadow)">
            {!items && !error ? <EmptyNote>Loading approvals…</EmptyNote> : null}
            {items && !visible.length ? <EmptyNote>No approval requests here. Submit from reconciliation after a passed or warning run.</EmptyNote> : null}
            <ul className="divide-y">
              {visible.map((row) => {
                const invoice = invoices[row.supplier_invoice_id];
                return (
                  <ListRow key={row.id} selected={row.id === selected?.id} onSelect={() => { setSelectedId(row.id); setOpen(true); }}>
                    <span className="flex flex-wrap items-center justify-between gap-2">
                      <span className="min-w-0">
                        <span className="block text-[13.5px] font-medium">{name(row, invoice)}</span>
                        <span className="block text-[12.5px] text-muted-foreground">
                          Submitted {when(row.submitted_at)}{invoice ? `, ${money(invoice.total)} ${invoice.currency}` : ""}
                        </span>
                      </span>
                      <Status tone={tone(row.status)}>{humanize(row.status)}</Status>
                    </span>
                  </ListRow>
                );
              })}
            </ul>
          </div>
        }
        detail={selected ? <Detail row={selected} invoice={invoices[selected.supplier_invoice_id]} operation={operationFor(selected)} /> : <EmptyNote>Select a request.</EmptyNote>}
      />
    </div>
  );
}
