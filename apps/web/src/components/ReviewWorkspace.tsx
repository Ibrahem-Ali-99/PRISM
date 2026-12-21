"use client";

import { type Dispatch, type SetStateAction, useMemo, useState } from "react";
import { StatusBadge } from "@/components/StatusBadge";
import { CatalogProduct, DocumentRow } from "@/lib/api";

export type ReviewField = {
  value?: string;
  raw?: string;
  normalized?: string;
  confidence?: number | null;
  confidence_basis?: string;
  source?: { page?: number; bbox?: { x0: number; y0: number; x1: number; y1: number } };
  validation_errors?: string[];
};

export type ReviewLineItem = {
  sku?: string;
  description?: string;
  qty?: number;
  unit_price?: number;
  line_total?: number;
  confidence?: number | null;
  confidence_basis?: string;
};

function confTone(conf: number | null | undefined, basis?: string) {
  if (basis === "llm_unverified") return "var(--warning)";
  if (conf === undefined || conf === null) return "var(--text-muted)";
  if (conf >= 0.8) return "var(--success)";
  if (conf >= 0.55) return "var(--warning)";
  return "var(--danger)";
}

function matchTone(status: string | undefined) {
  if (status === "confident" || status === "manual") return "var(--success)";
  if (status === "ambiguous" || status === "conflict") return "var(--warning)";
  return "var(--danger)";
}

export function ReviewWorkspace({
  doc,
  previewUrl,
  fields,
  setFields,
  lineItems,
  setLineItems,
  entityMatching,
  catalogSearch,
  setCatalogSearch,
  catalogHits,
  onSearchCatalog,
  activeField,
  setActiveField,
  versions,
  footer,
  initialPanel = "fields",
}: {
  doc: DocumentRow;
  previewUrl: string | null;
  fields: Record<string, ReviewField>;
  setFields: Dispatch<SetStateAction<Record<string, ReviewField>>>;
  lineItems: ReviewLineItem[];
  setLineItems: Dispatch<SetStateAction<ReviewLineItem[]>>;
  entityMatching: Record<string, unknown> | null;
  catalogSearch: string;
  setCatalogSearch: (v: string) => void;
  catalogHits: CatalogProduct[];
  onSearchCatalog: () => void;
  activeField: string | null;
  setActiveField: (k: string | null) => void;
  versions: { version: number; extraction_method: string }[];
  footer?: React.ReactNode;
  initialPanel?: "fields" | "lines" | "matching";
}) {
  const meta = useMemo(() => {
    const payload = (doc.review_payload ?? {}) as Record<string, unknown>;
    const readiness = payload.approval_readiness as Record<string, unknown> | undefined;
    return {
      docType: payload.document_type as string | undefined,
      method: payload.extraction_method as string | undefined,
      needsReview: payload.needs_review as boolean | undefined,
      validationErrors: (payload.validation_errors as string[]) ?? [],
      processingError: payload.processing_error as string | undefined,
      disclaimer: payload.disclaimer as string | undefined,
      readinessReasons: (readiness?.reasons as string[]) ?? [],
    };
  }, [doc]);

  const [panel, setPanel] = useState<"fields" | "lines" | "matching">(initialPanel);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <StatusBadge status={doc.status} />
        {meta.docType ? <StatusBadge status={meta.docType} /> : null}
        {meta.needsReview ? <StatusBadge status="pending" /> : <StatusBadge status="ready" />}
        {meta.method ? (
          <span className="text-[12px] text-[color:var(--text-muted)]">via {meta.method}</span>
        ) : null}
        {versions.length ? (
          <span className="text-[12px] text-[color:var(--text-muted)]">v{versions.map((v) => v.version).join(", ")}</span>
        ) : null}
      </div>
      {meta.disclaimer ? (
        <p className="text-[12px] rounded border px-3 py-2 border-amber-200 bg-amber-50 text-amber-900">
          {meta.disclaimer}
        </p>
      ) : null}
      {meta.processingError ? (
        <p className="text-[13px] text-[color:var(--danger)]">{meta.processingError}</p>
      ) : null}
      {meta.validationErrors.length > 0 || meta.readinessReasons.length > 0 ? (
        <div className="prism-card p-3 border-l-4" style={{ borderLeftColor: "var(--warning)" }}>
          <div className="text-[11px] uppercase tracking-[0.05em] text-[color:var(--text-muted)] mb-1">
            Validation & readiness
          </div>
          <ul className="text-[12px] text-[color:var(--text)] list-disc pl-4 space-y-0.5">
            {[...meta.validationErrors, ...meta.readinessReasons].map((e) => (
              <li key={e}>{e}</li>
            ))}
          </ul>
        </div>
      ) : null}

      <div className="grid gap-4 xl:grid-cols-[minmax(0,1.05fr)_minmax(0,0.95fr)] min-h-[720px]">
        <div className="prism-card flex flex-col overflow-hidden">
          <div className="px-4 py-3 border-b flex items-center justify-between" style={{ borderColor: "var(--border)" }}>
            <span className="text-[12px] font-medium uppercase tracking-[0.05em] text-[color:var(--text-muted)]">
              Source document
            </span>
            {activeField ? (
              <span className="text-[11px] text-[color:var(--accent)]">Highlighting {activeField}</span>
            ) : null}
          </div>
          <div className="flex-1 bg-[#1a1f24] p-2">
            {previewUrl && (doc.content_type === "application/pdf" || doc.content_type.startsWith("image/")) ? (
              doc.content_type === "application/pdf" ? (
                <iframe
                  src={previewUrl}
                  className="w-full h-[min(72vh,640px)] rounded bg-white"
                  title="Document preview"
                />
              ) : (
                /* Blob or static showcase URLs are not compatible with next/image */
                // eslint-disable-next-line @next/next/no-img-element
                <img
                  src={previewUrl}
                  alt="Document preview"
                  className="w-full max-h-[min(72vh,640px)] object-contain mx-auto rounded"
                />
              )
            ) : (
              <p className="text-[13px] text-white/70 p-4">Preview unavailable.</p>
            )}
          </div>
          {activeField && fields[activeField]?.source?.page ? (
            <div className="px-4 py-2 text-[11px] text-[color:var(--text-muted)] border-t" style={{ borderColor: "var(--border)" }}>
              Page {fields[activeField].source?.page}
              {fields[activeField].source?.bbox
                ? ` · region (${fields[activeField].source?.bbox?.x0?.toFixed(0)}, ${fields[activeField].source?.bbox?.y0?.toFixed(0)})`
                : ""}
            </div>
          ) : null}
        </div>

        <div className="prism-card flex flex-col min-h-0">
          <div className="flex border-b" style={{ borderColor: "var(--border)" }}>
            {(
              [
                ["fields", "Header fields"],
                ["lines", "Line items"],
                ["matching", "Entity match"],
              ] as const
            ).map(([id, label]) => (
              <button
                key={id}
                type="button"
                className="flex-1 px-3 py-2.5 text-[12px] font-medium"
                style={{
                  background: panel === id ? "var(--surface-muted)" : "transparent",
                  color: panel === id ? "var(--accent)" : "var(--text-muted)",
                  borderBottom: panel === id ? "2px solid var(--accent)" : "2px solid transparent",
                }}
                onClick={() => setPanel(id)}
              >
                {label}
              </button>
            ))}
          </div>
          <div className="flex-1 overflow-auto p-4 space-y-4">
            {panel === "fields" ? (
              Object.keys(fields).length === 0 ? (
                <p className="text-[13px] text-[color:var(--text-muted)]">No extracted fields.</p>
              ) : (
                Object.entries(fields).map(([key, field]) => (
                  <div key={key}>
                    <div className="flex justify-between mb-1">
                      <label className="text-[11px] uppercase tracking-[0.05em] text-[color:var(--text-muted)]">
                        {key.replace(/_/g, " ")}
                      </label>
                      <span className="text-[11px]" style={{ color: confTone(field.confidence, field.confidence_basis) }}>
                        {field.confidence != null ? `${Math.round(field.confidence * 100)}%` : "—"}
                        {field.confidence_basis ? ` · ${field.confidence_basis}` : ""}
                      </span>
                    </div>
                    <input
                      className="w-full border rounded-[6px] px-3 py-2 text-[13px] bg-white"
                      style={{ borderColor: activeField === key ? "var(--accent)" : "var(--border)" }}
                      value={field.value ?? field.normalized ?? ""}
                      onFocus={() => setActiveField(key)}
                      onBlur={() => setActiveField(null)}
                      onChange={(e) =>
                        setFields((prev) => ({ ...prev, [key]: { ...prev[key], value: e.target.value } }))
                      }
                    />
                    {field.validation_errors?.length ? (
                      <p className="mt-1 text-[11px] text-[color:var(--danger)]">{field.validation_errors.join(", ")}</p>
                    ) : null}
                  </div>
                ))
              )
            ) : null}

            {panel === "lines" ? (
              lineItems.length === 0 ? (
                <p className="text-[13px] text-[color:var(--text-muted)]">No line items.</p>
              ) : (
                <div className="overflow-x-auto -mx-2">
                  <table className="prism-table text-[13px]">
                    <thead>
                      <tr>
                        <th>SKU / description</th>
                        <th>Qty</th>
                        <th>Unit</th>
                        <th>Line total</th>
                      </tr>
                    </thead>
                    <tbody>
                      {lineItems.map((row, idx) => (
                        <tr key={idx}>
                          <td>
                            <input
                              className="border rounded px-2 py-1 w-full min-w-[140px]"
                              value={row.description ?? row.sku ?? ""}
                              onChange={(e) =>
                                setLineItems((prev) => {
                                  const next = [...prev];
                                  next[idx] = { ...next[idx], description: e.target.value };
                                  return next;
                                })
                              }
                            />
                          </td>
                          <td>
                            <input
                              type="number"
                              className="border rounded px-2 py-1 w-16"
                              value={row.qty ?? ""}
                              onChange={(e) =>
                                setLineItems((prev) => {
                                  const next = [...prev];
                                  next[idx] = { ...next[idx], qty: Number(e.target.value) };
                                  return next;
                                })
                              }
                            />
                          </td>
                          <td>
                            <input
                              type="number"
                              className="border rounded px-2 py-1 w-20"
                              value={row.unit_price ?? ""}
                              onChange={(e) =>
                                setLineItems((prev) => {
                                  const next = [...prev];
                                  next[idx] = { ...next[idx], unit_price: Number(e.target.value) };
                                  return next;
                                })
                              }
                            />
                          </td>
                          <td className="tabular-nums text-[color:var(--text-muted)]">
                            {row.line_total ?? (row.qty && row.unit_price ? row.qty * row.unit_price : "—")}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )
            ) : null}

            {panel === "matching" ? (
              !entityMatching ? (
                <p className="text-[13px] text-[color:var(--text-muted)]">Run matching after catalog sync.</p>
              ) : (
                <div className="space-y-3 text-[13px]">
                  {entityMatching.supplier && typeof entityMatching.supplier === "object" ? (
                    <div className="rounded-lg border p-3" style={{ borderColor: "var(--border)" }}>
                      <div className="flex justify-between">
                        <strong>Supplier</strong>
                        <span style={{ color: matchTone((entityMatching.supplier as { status?: string }).status) }}>
                          {(entityMatching.supplier as { status?: string }).status}
                        </span>
                      </div>
                      <p className="mt-1">
                        {(entityMatching.supplier as { selected_display?: string }).selected_display ?? "—"}
                      </p>
                    </div>
                  ) : null}
                  {Array.isArray(entityMatching.line_items) &&
                    (entityMatching.line_items as Record<string, unknown>[]).map((row, idx) => (
                      <div key={idx} className="rounded-lg border p-3" style={{ borderColor: "var(--border)" }}>
                        <div className="flex justify-between">
                          <span>Line {idx + 1}</span>
                          <span style={{ color: matchTone(row.status as string) }}>{String(row.status)}</span>
                        </div>
                        <p>{String(row.selected_display ?? "Unmatched")}</p>
                        {Array.isArray(row.candidates) && (row.candidates as { display_name?: string; score?: number }[]).length > 0 ? (
                          <ul className="mt-2 text-[11px] list-disc pl-4 text-[color:var(--text-muted)]">
                            {(row.candidates as { display_name?: string; score?: number }[]).slice(0, 4).map((c, i) => (
                              <li key={i}>
                                {c.display_name} ({c.score?.toFixed(2)})
                              </li>
                            ))}
                          </ul>
                        ) : null}
                      </div>
                    ))}
                  <div className="flex gap-2 pt-2">
                    <input
                      className="flex-1 border rounded px-2 py-1.5 text-[12px]"
                      placeholder="Search catalog…"
                      value={catalogSearch}
                      onChange={(e) => setCatalogSearch(e.target.value)}
                    />
                    <button type="button" className="text-[12px] border rounded px-3" onClick={onSearchCatalog}>
                      Search
                    </button>
                  </div>
                  {catalogHits.length > 0 ? (
                    <ul className="text-[11px] list-disc pl-4 text-[color:var(--text-muted)]">
                      {catalogHits.map((p) => (
                        <li key={p.id}>
                          {p.name} · {p.sku ?? p.mpn}
                        </li>
                      ))}
                    </ul>
                  ) : null}
                </div>
              )
            ) : null}
          </div>
          {footer ? (
            <div className="px-4 py-3 border-t flex flex-wrap gap-2 justify-end" style={{ borderColor: "var(--border)" }}>
              {footer}
            </div>
          ) : null}
        </div>
      </div>
    </div>
  );
}