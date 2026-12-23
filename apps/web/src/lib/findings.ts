import type { ReconException } from "@/lib/api";

/** The same discrepancy reported by repeated reconciliation runs, shown once. */
export type Finding = {
  key: string;
  severity: string;
  reason: string;
  message: string;
  line: number | null;
  invoiceId: string;
  runs: number;
  latest: ReconException;
};

const SEVERITY_RANK: Record<string, number> = { critical: 0, high: 1, medium: 2, low: 3 };

export function groupFindings(exceptions: ReconException[]): Finding[] {
  const groups = new Map<string, ReconException[]>();
  for (const item of exceptions) {
    const key = [item.supplier_invoice_id, item.reason_code, item.line_index, item.severity, item.message].join("|");
    groups.set(key, [...(groups.get(key) ?? []), item]);
  }
  return [...groups]
    .map(([key, items]) => {
      const latest = items.reduce((a, b) => (a.created_at > b.created_at ? a : b));
      return {
        key,
        severity: latest.severity,
        reason: latest.reason_code,
        message: latest.message,
        line: latest.line_index,
        invoiceId: latest.supplier_invoice_id,
        runs: new Set(items.map((item) => item.reconciliation_run_id)).size,
        latest,
      };
    })
    .sort((a, b) => (SEVERITY_RANK[a.severity] ?? 9) - (SEVERITY_RANK[b.severity] ?? 9) || b.runs - a.runs);
}

export const isOpen = (item: ReconException) => item.workflow_status !== "resolved" && item.workflow_status !== "dismissed";
