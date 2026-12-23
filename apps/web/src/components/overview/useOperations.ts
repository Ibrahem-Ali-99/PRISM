"use client";

import { useEffect, useState } from "react";
import { api, ApprovalRow, DocumentRow, ErpOperation, ReconException, ReconciliationWorkspace } from "@/lib/api";

/** Reconciliation is stored per document, so only this many are asked for. */
const WORKSPACE_LIMIT = 25;

export type Operations = {
  documents: DocumentRow[] | null;
  documentsTotal: number;
  duplicateUploads: number | null;
  /** The summary endpoint's own count, shown only when it disagrees with the list. */
  summaryTotal: number | null;
  /** Invoices behind the reconciliation views loaded for these documents. */
  linkedInvoices: string[] | null;
  exceptions: ReconException[] | null;
  approvals: ApprovalRow[] | null;
  erp: ErpOperation[] | null;
  odoo: { reachable?: boolean; catalog?: string; purchases?: string } | null;
  audit: { id: string; action: string; resource_type: string; resource_id: string; created_at: string }[] | null;
  outcomes: Record<string, string> | null;
};

const EMPTY: Operations = {
  documents: null, documentsTotal: 0, duplicateUploads: null, summaryTotal: null, linkedInvoices: null, exceptions: null, approvals: null, erp: null,
  odoo: null, audit: null, outcomes: null,
};

/** Each source loads on its own: a role without access to one still sees the rest. */
export function useOperations() {
  const [data, setData] = useState<Operations>(EMPTY);
  const [loading, setLoading] = useState(true);
  const [unavailable, setUnavailable] = useState<string[]>([]);

  useEffect(() => {
    let live = true;
    const patch = (part: Partial<Operations>) => live && setData((previous) => ({ ...previous, ...part }));
    const missing = (name: string) => () => live && setUnavailable((previous) => [...new Set([...previous, name])]);

    const documents = api.documents().then(async (result) => {
      patch({ documents: result.items, documentsTotal: result.total });
      const processed = result.items.filter((doc) => doc.status === "ready").slice(0, WORKSPACE_LIMIT);
      const workspaces = await Promise.all(
        processed.map((doc) =>
          api.reconciliationWorkspace(doc.id).then(
            (workspace: ReconciliationWorkspace) => ({ id: doc.id, outcome: workspace.latest_run?.outcome, invoice: workspace.invoice?.id }),
            () => ({ id: doc.id, outcome: undefined, invoice: undefined }),
          ),
        ),
      );
      patch({
        outcomes: Object.fromEntries(workspaces.flatMap((w) => (w.outcome ? [[w.id, w.outcome]] : []))),
        linkedInvoices: workspaces.flatMap((w) => (w.invoice ? [w.invoice] : [])),
      });
    }, missing("documents"));

    Promise.all([
      documents,
      api.overview().then((m) => patch({ duplicateUploads: m.documents_duplicate, summaryTotal: m.documents_total }), missing("metrics")),
      api.exceptions().then((exceptions) => patch({ exceptions }), missing("exceptions")),
      api.listApprovals().then((r) => patch({ approvals: r.items }), missing("approvals")),
      api.erpOperations().then((erp) => patch({ erp }), missing("ERP operations")),
      api.integrationStatus().then(
        (status) => {
          const odoo = (status.odoo ?? {}) as { reachable?: boolean };
          patch({
            odoo: {
              reachable: odoo.reachable,
              catalog: status.last_catalog_sync as string | undefined,
              purchases: status.last_purchase_sync as string | undefined,
            },
          });
        },
        missing("integration status"),
      ),
      api.audit().then((audit) => patch({ audit }), missing("audit log")),
    ]).finally(() => live && setLoading(false));

    return () => {
      live = false;
    };
  }, []);

  return { data, loading, unavailable };
}
