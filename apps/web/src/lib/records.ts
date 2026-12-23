import type { Highlight, ReviewPayload } from "@/components/review/types";
import type { DocumentRow } from "@/lib/api";
import { fieldLabel } from "@/lib/present";

export const payloadOf = (doc: DocumentRow | null | undefined) => (doc?.review_payload ?? {}) as ReviewPayload;

export function fieldValue(doc: DocumentRow, key: string): string {
  const field = payloadOf(doc).fields?.[key];
  return String(field?.value ?? field?.normalized ?? "");
}

export function highlightsOf(doc: DocumentRow): Highlight[] {
  return Object.entries(payloadOf(doc).fields ?? {}).flatMap(([key, field]) =>
    field.source?.bbox ? [{ key, label: fieldLabel(key), page: field.source.page ?? 1, bbox: field.source.bbox }] : [],
  );
}
