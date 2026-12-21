"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { LoadingState } from "@/components/LoadingState";
import { PageHeader } from "@/components/PageHeader";
import { StatusBadge } from "@/components/StatusBadge";
import { api, ApprovalRow } from "@/lib/api";

export default function ApprovalsPage() {
  const [items, setItems] = useState<ApprovalRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    api
      .listApprovals()
      .then((res) => setItems(res.items))
      .catch(() => setError("Unable to load approval queue."))
      .finally(() => setLoading(false));
  }, []);

  return (
    <div>
      <PageHeader title="Approvals" subtitle="Reconciliation sign-off before ERP authorization." />
      {error ? <p className="mb-4 text-[13px] text-[color:var(--danger)]">{error}</p> : null}
      {loading ? (
        <LoadingState label="Loading approvals" />
      ) : items.length === 0 ? (
        <div className="prism-card p-6 text-[13px] text-[color:var(--text-muted)]">
          No approval requests yet. Submit from reconciliation after a passed or warning run.
        </div>
      ) : (
        <div className="prism-card overflow-hidden">
          <table className="prism-table">
            <thead>
              <tr>
                <th>Status</th>
                <th>Submitted</th>
                <th>Reconciliation run</th>
                <th>Invoice</th>
              </tr>
            </thead>
            <tbody>
              {items.map((row) => (
                <tr key={row.id}>
                  <td>
                    <StatusBadge status={row.status} />
                  </td>
                  <td className="text-[13px] tabular-nums">{new Date(row.submitted_at).toLocaleString()}</td>
                  <td>
                    <Link className="text-[color:var(--accent)] hover:underline text-[13px]" href="/reconciliation">
                      {row.reconciliation_run_id.slice(0, 8)}…
                    </Link>
                  </td>
                  <td className="text-[13px] font-mono text-[12px]">{row.supplier_invoice_id.slice(0, 8)}…</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}