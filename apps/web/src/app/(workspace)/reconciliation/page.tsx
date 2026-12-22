"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { PageHeader } from "@/components/PageHeader";
import { api, DocumentRow, ReconciliationWorkspace } from "@/lib/api";
import { writeControlProps } from "@/showcase/config";

export default function ReconciliationPage() {
  const [docs, setDocs] = useState<DocumentRow[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [workspace, setWorkspace] = useState<ReconciliationWorkspace | null>(null);
  const [message, setMessage] = useState("");
  const [syncMsg, setSyncMsg] = useState("");

  const loadDocs = useCallback(async () => {
    const res = await api.documents({ status: "ready" });
    setDocs(res.items);
  }, []);

  useEffect(() => {
    loadDocs().catch(() => setMessage("Failed to load documents."));
  }, [loadDocs]);

  useEffect(() => {
    if (!selectedId && docs[0]) setSelectedId(docs[0].id);
  }, [docs, selectedId]);

  useEffect(() => {
    if (!selectedId) return;
    api
      .reconciliationWorkspace(selectedId)
      .then(setWorkspace)
      .catch(() => setWorkspace(null));
  }, [selectedId]);

  async function runReconciliation() {
    if (!selectedId) return;
    setMessage("Running reconciliation…");
    try {
      const run = await api.runReconciliation(selectedId);
      setMessage(`Reconciliation ${run.outcome ?? run.status} (${run.duration_ms ?? "—"} ms)`);
      const ws = await api.reconciliationWorkspace(selectedId);
      setWorkspace(ws);
    } catch {
      setMessage("Reconciliation failed — ensure entity matching and PO sync are complete.");
    }
  }

  async function syncPurchases() {
    setSyncMsg("Syncing purchase data from Odoo…");
    try {
      const run = await api.syncOdooPurchases();
      setSyncMsg(`Purchase sync ${run.status}: ${run.records_upserted} upserted / ${run.records_seen} seen`);
    } catch {
      setSyncMsg("Purchase sync failed.");
    }
  }

  const po = workspace?.purchase_order as Record<string, unknown> | null;
  const poLines = (po?.lines as Record<string, string>[] | undefined) ?? [];
  const lineResults =
    (workspace?.latest_run?.result_payload?.line_results as Record<string, string>[] | undefined) ?? [];
  const latestRunId = workspace?.latest_run?.id;

  async function submitApproval() {
    if (!latestRunId) return;
    setMessage("Submitting for approval…");
    try {
      const res = await api.submitApproval(latestRunId);
      setMessage(`Approval submitted: ${res.id}`);
    } catch {
      setMessage("Submit approval failed (need passed/warning reconciliation).");
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader title="Reconciliation" subtitle="Three-way match: invoice, purchase order, and goods receipt." />
      <div className="prism-card flex flex-wrap items-center gap-3 p-4">
        <button type="button" className="rounded-md bg-[var(--accent)] px-3 py-2 text-sm text-white" {...writeControlProps} onClick={syncPurchases}>
          Sync POs & receipts (Odoo read-only)
        </button>
        <span className="text-sm text-[var(--muted)]">{syncMsg}</span>
      </div>
      <div className="grid gap-4 lg:grid-cols-4">
        <div className="prism-card lg:col-span-1 p-3">
          <h3 className="mb-2 text-sm font-medium">Documents</h3>
          <ul className="max-h-96 space-y-1 overflow-y-auto text-sm">
            {docs.map((d) => (
              <li key={d.id}>
                <button
                  type="button"
                  className={`w-full rounded px-2 py-1 text-left ${selectedId === d.id ? "bg-[var(--accent)] text-white" : "hover:bg-[var(--surface)]"}`}
                  onClick={() => setSelectedId(d.id)}
                >
                  {d.filename}
                </button>
              </li>
            ))}
          </ul>
          {selectedId && (
            <Link className="mt-2 block text-xs text-[var(--accent)]" href={`/extraction-review/${selectedId}`}>
              Open extraction review →
            </Link>
          )}
        </div>
        <div className="prism-card lg:col-span-3 space-y-4 p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="font-medium">Three-way workspace</h3>
            <div className="flex gap-2">
              <button
                type="button"
                className="rounded-md border border-[var(--border)] px-3 py-1 text-sm"
                {...writeControlProps}
                onClick={runReconciliation}
              >
                Run reconciliation
              </button>
              <button
                type="button"
                className="rounded-md border border-[var(--border)] px-3 py-1 text-sm"
                {...writeControlProps}
                onClick={submitApproval}
              >
                Submit for approval
              </button>
            </div>
          </div>
          <p className="text-sm text-[var(--muted)]">{message}</p>
          {!workspace && (
            <p className="text-sm text-[var(--muted)]">Select a document with extraction and entity matches.</p>
          )}
          {workspace && (
            <>
              <div className="grid gap-3 md:grid-cols-3 text-sm">
                <div className="rounded border border-[var(--border)] p-3">
                  <h4 className="mb-1 font-medium">Invoice</h4>
                  <p>{workspace.invoice.number}</p>
                  <p className="font-mono text-xs">
                    {workspace.invoice.subtotal} + tax {workspace.invoice.tax_total} = {workspace.invoice.grand_total}{" "}
                    {workspace.invoice.currency}
                  </p>
                </div>
                <div className="rounded border border-[var(--border)] p-3">
                  <h4 className="mb-1 font-medium">Purchase order</h4>
                  {po ? (
                    <>
                      <p>{String(po.name)}</p>
                      <p className="text-xs text-[var(--muted)]">{poLines.length} line(s)</p>
                    </>
                  ) : (
                    <p className="text-[var(--muted)]">No PO linked</p>
                  )}
                </div>
                <div className="rounded border border-[var(--border)] p-3">
                  <h4 className="mb-1 font-medium">Goods receipts</h4>
                  <p>{workspace.goods_receipts.length} receipt(s)</p>
                  <p className="text-xs text-[var(--muted)]">Policy v{workspace.tolerance_policy.version}</p>
                </div>
              </div>
              {workspace.latest_run && (
                <p className="text-sm">
                  Latest outcome:{" "}
                  <span className="font-medium">{workspace.latest_run.outcome ?? workspace.latest_run.status}</span>
                </p>
              )}
              <div className="overflow-x-auto">
                <table className="prism-table w-full text-xs">
                  <thead>
                    <tr>
                      <th>Line</th>
                      <th>Ordered</th>
                      <th>Received</th>
                      <th>Prev. billed</th>
                      <th>Invoiced</th>
                      <th>Remaining</th>
                      <th>Unit (inv / PO)</th>
                      <th>Outcome</th>
                    </tr>
                  </thead>
                  <tbody>
                    {lineResults.map((lr) => (
                      <tr key={lr.line_index}>
                        <td>{lr.line_index}</td>
                        <td>{lr.ordered_qty ?? "—"}</td>
                        <td>{lr.received_qty ?? "—"}</td>
                        <td>{lr.previously_invoiced_qty ?? "—"}</td>
                        <td>{lr.invoiced_qty}</td>
                        <td>{lr.remaining_qty ?? "—"}</td>
                        <td>
                          {lr.unit_price_invoice} / {lr.unit_price_po ?? "—"}
                        </td>
                        <td>{lr.outcome}</td>
                      </tr>
                    ))}
                    {!lineResults.length && (
                      <tr>
                        <td colSpan={8} className="text-[var(--muted)]">
                          Run reconciliation to populate line-level results.
                        </td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}