"use client";

import { useCallback, useEffect, useState } from "react";
import { PageHeader } from "@/components/PageHeader";
import { api, ReconException } from "@/lib/api";
import { writeControlProps } from "@/showcase/config";

export default function ExceptionsPage() {
  const [items, setItems] = useState<ReconException[]>([]);
  const [severity, setSeverity] = useState("");
  const [status, setStatus] = useState("");
  const [selected, setSelected] = useState<ReconException | null>(null);
  const [note, setNote] = useState("");
  const [message, setMessage] = useState("");

  const load = useCallback(async () => {
    const rows = await api.exceptions({
      severity: severity || undefined,
      status: status || undefined,
    });
    setItems(rows);
  }, [severity, status]);

  useEffect(() => {
    load().catch(() => setMessage("Failed to load exceptions."));
  }, [load]);

  async function resolve() {
    if (!selected) return;
    try {
      await api.resolveException(selected.id, note || "Resolved in workspace");
      setNote("");
      setMessage("Exception resolved.");
      setSelected(null);
      await load();
    } catch {
      setMessage("Resolve failed.");
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader title="Exceptions" subtitle="Assign, investigate, and resolve reconciliation variances." />
      <div className="prism-card flex flex-wrap gap-3 p-4 text-sm">
        <label className="flex items-center gap-2">
          Severity
          <select
            className="rounded border border-[var(--border)] bg-transparent px-2 py-1"
            value={severity}
            onChange={(e) => setSeverity(e.target.value)}
          >
            <option value="">All</option>
            <option value="critical">Critical</option>
            <option value="high">High</option>
            <option value="medium">Medium</option>
            <option value="low">Low</option>
          </select>
        </label>
        <label className="flex items-center gap-2">
          Status
          <select
            className="rounded border border-[var(--border)] bg-transparent px-2 py-1"
            value={status}
            onChange={(e) => setStatus(e.target.value)}
          >
            <option value="">All</option>
            <option value="open">Open</option>
            <option value="assigned">Assigned</option>
            <option value="resolved">Resolved</option>
            <option value="dismissed">Dismissed</option>
          </select>
        </label>
        <span className="text-[var(--muted)]">{message}</span>
      </div>
      <div className="grid gap-4 lg:grid-cols-3">
        <div className="lg:col-span-2 overflow-x-auto prism-card">
          <table className="prism-table w-full text-sm">
            <thead>
              <tr>
                <th>Severity</th>
                <th>Reason</th>
                <th>Line</th>
                <th>Status</th>
                <th>Message</th>
              </tr>
            </thead>
            <tbody>
              {items.map((ex) => (
                <tr
                  key={ex.id}
                  className="cursor-pointer hover:bg-[var(--surface)]"
                  onClick={() => setSelected(ex)}
                >
                  <td>{ex.severity}</td>
                  <td className="font-mono text-xs">{ex.reason_code}</td>
                  <td>{ex.line_index ?? "—"}</td>
                  <td>{ex.workflow_status}</td>
                  <td className="max-w-xs truncate">{ex.message}</td>
                </tr>
              ))}
              {!items.length && (
                <tr>
                  <td colSpan={5} className="text-[var(--muted)]">
                    No exceptions — run reconciliation on an invoice to generate findings.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
        <div className="prism-card p-4 text-sm">
          <h3 className="mb-2 font-medium">Details &amp; resolution</h3>
          {!selected && <p className="text-[var(--muted)]">Select an exception row.</p>}
          {selected && (
            <div className="space-y-3">
              <p>{selected.message}</p>
              {selected.expected_values && (
                <pre className="overflow-x-auto rounded bg-[var(--surface)] p-2 text-xs">
                  Expected: {JSON.stringify(selected.expected_values, null, 2)}
                </pre>
              )}
              {selected.observed_values && (
                <pre className="overflow-x-auto rounded bg-[var(--surface)] p-2 text-xs">
                  Observed: {JSON.stringify(selected.observed_values, null, 2)}
                </pre>
              )}
              <textarea
                className="w-full rounded border border-[var(--border)] bg-transparent p-2 text-sm"
                {...writeControlProps}
                placeholder="Resolution note…"
                value={note}
                onChange={(e) => setNote(e.target.value)}
              />
              <button
                type="button"
                className="rounded-md bg-[var(--accent)] px-3 py-2 text-sm text-white"
                {...writeControlProps}
                onClick={resolve}
              >
                Mark resolved
              </button>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}