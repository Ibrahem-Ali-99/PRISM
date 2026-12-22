"use client";

import { useCallback, useEffect, useState } from "react";
import { PageHeader } from "@/components/PageHeader";
import { api, ErpOperation } from "@/lib/api";
import { writeControlProps } from "@/showcase/config";

export default function IntegrationsPage() {
  const [status, setStatus] = useState<Record<string, unknown> | null>(null);
  const [ops, setOps] = useState<ErpOperation[]>([]);
  const [message, setMessage] = useState("");

  const refresh = useCallback(async () => {
    const [st, erp] = await Promise.all([api.integrationStatus(), api.erpOperations()]);
    setStatus(st);
    setOps(erp);
  }, []);

  useEffect(() => {
    refresh().catch(() => setMessage("Failed to load integration status."));
  }, [refresh]);

  async function run(fn: () => Promise<unknown>, label: string) {
    setMessage(`${label}…`);
    try {
      await fn();
      await refresh();
      setMessage(`${label} completed.`);
    } catch {
      setMessage(`${label} failed.`);
    }
  }

  const odoo = (status?.odoo as Record<string, unknown>) || {};

  return (
    <div className="space-y-6">
      <PageHeader title="Integrations" subtitle="Odoo connectivity, catalog sync, and authorized ERP outbox." />
      <div className="prism-card grid gap-3 p-4 text-sm md:grid-cols-3">
        <div className="rounded border border-[var(--border)] p-3">
          <h3 className="font-medium">Odoo (local)</h3>
          <p className={odoo.reachable ? "text-green-700" : "text-red-700"}>
            {odoo.reachable ? "Reachable" : "Unreachable"}
          </p>
          {typeof odoo.error === "string" && <p className="text-xs text-[var(--muted)]">{odoo.error}</p>}
        </div>
        <div className="rounded border border-[var(--border)] p-3">
          <h3 className="font-medium">Last catalog sync</h3>
          <p>{String(status?.last_catalog_sync ?? "—")}</p>
        </div>
        <div className="rounded border border-[var(--border)] p-3">
          <h3 className="font-medium">Last purchase sync</h3>
          <p>{String(status?.last_purchase_sync ?? "—")}</p>
        </div>
      </div>
      <div className="prism-card flex flex-wrap gap-2 p-4">
        <button
          type="button"
          className="rounded-md bg-[var(--accent)] px-3 py-2 text-sm text-white"
          {...writeControlProps}
          onClick={() => run(() => api.syncIntegrationCatalog(), "Catalog sync")}
        >
          Sync catalog
        </button>
        <button
          type="button"
          className="rounded-md border border-[var(--border)] px-3 py-2 text-sm"
          {...writeControlProps}
          onClick={() => run(() => api.syncIntegrationPurchases(), "Purchase sync")}
        >
          Sync POs & receipts
        </button>
        <button
          type="button"
          className="rounded-md border border-[var(--border)] px-3 py-2 text-sm"
          {...writeControlProps}
          onClick={() => run(() => api.syncIntegrationVendorBills(), "Vendor bill read sync")}
        >
          Sync vendor bills (read-only)
        </button>
        <span className="text-sm text-[var(--muted)]">{message}</span>
      </div>
      <div className="prism-card overflow-x-auto p-4">
        <h3 className="mb-2 font-medium">ERP operations (outbox)</h3>
        <table className="prism-table w-full text-xs">
          <thead>
            <tr>
              <th>Status</th>
              <th>Type</th>
              <th>ERP ID</th>
              <th>Attempts</th>
              <th>Authorized</th>
              <th>Error</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {ops.map((op) => (
              <tr key={op.id}>
                <td>{op.status}</td>
                <td>{op.operation_type}</td>
                <td className="font-mono">{op.erp_external_id ?? "—"}</td>
                <td>{op.attempts}</td>
                <td>{op.sync_authorized_at ? "yes" : "no"}</td>
                <td className="max-w-xs truncate">{op.last_error ?? "—"}</td>
                <td className="space-x-2">
                  {!op.sync_authorized_at && op.status === "pending" && (
                    <button
                      type="button"
                      className="text-[var(--accent)]"
                      {...writeControlProps}
                      onClick={() => run(() => api.authorizeErpOperation(op.id), "Authorize sync")}
                    >
                      Authorize
                    </button>
                  )}
                  {op.sync_authorized_at && op.status !== "succeeded" && (
                    <button
                      type="button"
                      className="text-[var(--accent)]"
                      {...writeControlProps}
                      onClick={() => run(() => api.retryErpOperation(op.id), "Sync")}
                    >
                      Sync
                    </button>
                  )}
                </td>
              </tr>
            ))}
            {!ops.length && (
              <tr>
                <td colSpan={7} className="text-[var(--muted)]">
                  No ERP operations yet.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}