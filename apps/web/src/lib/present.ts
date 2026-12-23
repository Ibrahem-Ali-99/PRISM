/** Turns recorded identifiers and reason codes into words a reviewer can act on. */
export type Tone = "success" | "warning" | "danger" | "info" | "neutral";

export function displayName(filename: string): string {
  return filename.replace(/^\[SYNTHETIC DEMO\]\s*/i, "").replace(/^([0-9a-f]{8})-[0-9a-f-]{27}_/i, "$1… ");
}

export function humanize(code: string): string {
  const text = code.replace(/[_:]+/g, " ").trim().replace(/\b(po|erp|sku|grn|ocr|pdf)\b/gi, (word) => word.toUpperCase());
  return text.charAt(0).toUpperCase() + text.slice(1);
}

const FIELD_LABELS: Record<string, string> = {
  vendor: "Supplier",
  invoice_number: "Invoice number",
  document_number: "Document number",
  document_date: "Invoice date",
  po_reference: "PO reference",
  po_number: "PO number",
  grn_number: "Goods receipt number",
  currency: "Currency",
  subtotal: "Subtotal",
  tax: "Tax",
  tax_total: "Tax total",
  total: "Total",
  total_due: "Total due",
};

export const fieldLabel = (key: string) => FIELD_LABELS[key] ?? humanize(key);
export const FIELD_ORDER = Object.keys(FIELD_LABELS);

const REASONS: Record<string, string> = {
  line_items_vs_total_mismatch: "Line items do not add up to the invoice total",
  line_items_vs_subtotal_mismatch: "Line items do not add up to the subtotal",
  financial_totals_inconsistent: "Subtotal, tax and total are inconsistent",
  scan_default_review_required: "Scanned document: a person must review it",
};

export function reasonText(code: string): string {
  const [kind, field] = code.split(":");
  if (kind === "missing_field" && field) return `${fieldLabel(field)} was not found`;
  if (kind === "weak_evidence_basis" && field) return `${fieldLabel(field)} rests on weak evidence`;
  return REASONS[code] ?? humanize(code);
}

/** "ready" is the pipeline's word for processing finished. It says nothing about financial approval. */
export function processingStatus(status: string): { label: string; tone: Tone } {
  const map: Record<string, { label: string; tone: Tone }> = {
    ready: { label: "Processed", tone: "info" },
    processing: { label: "Processing", tone: "info" },
    queued: { label: "Queued", tone: "neutral" },
    failed: { label: "Failed", tone: "danger" },
    duplicate: { label: "Duplicate", tone: "neutral" },
  };
  return map[status] ?? { label: humanize(status), tone: "neutral" };
}

type Payload = {
  fields?: Record<string, unknown>;
  needs_review?: boolean;
  validation_errors?: string[] | null;
  approval_readiness?: { reasons?: string[] };
};

export function reviewState(doc: { status: string; review_payload: Record<string, unknown> | null }): {
  label: string;
  tone: Tone;
  reasons: string[];
} {
  const payload = (doc.review_payload ?? {}) as Payload;
  const reasons = [...new Set([...(payload.validation_errors ?? []), ...(payload.approval_readiness?.reasons ?? [])])];
  if (doc.status === "failed") return { label: "Processing failed", tone: "danger", reasons };
  if (doc.status === "duplicate") return { label: "Not reviewed", tone: "neutral", reasons };
  if (!payload.fields) return { label: "Awaiting extraction", tone: "neutral", reasons };
  if (payload.validation_errors?.length) return { label: "Validation issues", tone: "danger", reasons };
  if (payload.needs_review || reasons.length) return { label: "Needs review", tone: "warning", reasons };
  return { label: "No issues flagged", tone: "success", reasons };
}

export function money(value: unknown): string {
  const number = Number(value);
  return value === null || value === undefined || value === "" || Number.isNaN(number)
    ? "—"
    : number.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

export function when(iso: string): string {
  return new Date(iso).toLocaleString("en-GB", { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });
}
