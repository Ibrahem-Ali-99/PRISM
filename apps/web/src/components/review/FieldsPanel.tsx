import { Status } from "@/components/prism/Status";
import { EmptyNote } from "@/components/prism/Panel";
import { FIELD_ORDER, fieldLabel, humanize, reasonText, Tone } from "@/lib/present";
import type { ReviewField } from "./types";

const EXPECTED = ["vendor", "invoice_number", "document_date", "total_due"];
const BASIS: Record<string, string> = {
  deterministic_text_match: "text match",
  llm_unverified: "model reading, unverified",
  manual: "entered by a person",
  manual_entry: "entered by a person",
};

function provenance(field: ReviewField, value: string, original: string, weak: boolean): { label: string; tone: Tone } {
  if (value !== original) return { label: "Edited, not saved", tone: "info" };
  if (!value) return { label: "Missing", tone: "danger" };
  if (field.confidence_basis?.startsWith("manual")) return { label: "Entered manually", tone: "info" };
  if (field.validation_errors?.length) return { label: "Failed validation", tone: "danger" };
  if (weak || field.confidence_basis === "llm_unverified" || (field.confidence != null && field.confidence < 0.8)) {
    return { label: "Uncertain", tone: "warning" };
  }
  return { label: "Extracted", tone: "neutral" };
}

export function FieldsPanel({
  fields,
  original,
  reasons,
  readOnly,
  activeKey,
  setActiveKey,
  onChange,
}: {
  fields: Record<string, ReviewField>;
  original: Record<string, ReviewField>;
  reasons: string[];
  readOnly: boolean;
  activeKey: string | null;
  setActiveKey: (key: string | null) => void;
  onChange: (key: string, value: string) => void;
}) {
  const rank = (key: string) => (FIELD_ORDER.indexOf(key) + 1 || 99);
  const keys = Object.keys(fields);
  if (!keys.length) return <EmptyNote>No fields were extracted from this document.</EmptyNote>;
  const absent = EXPECTED.filter((key) => !(key in fields) && !(key === "total_due" && "total" in fields));
  const read = (field?: ReviewField) => String(field?.value ?? field?.normalized ?? "");

  const bases = new Set(Object.values(fields).map((field) => field.confidence_basis).filter(Boolean) as string[]);
  const basisName = (basis: string) => BASIS[basis] ?? humanize(basis).toLowerCase();
  const sharedBasis = bases.size === 1 ? [...bases][0] : null;

  return (
    <div className="@container p-3">
      <p className="px-1 pb-2.5 text-[13px] text-muted-foreground">
        {sharedBasis ? `All values: ${basisName(sharedBasis)}. ` : ""}Percentages are extraction confidence.
      </p>
      <ul className="grid gap-2 @[400px]:grid-cols-2">
        {[...keys, ...absent]
          .sort((a, b) => rank(a) - rank(b))
          .map((key) => {
            const field = fields[key] ?? {};
            const value = read(field);
            const state = provenance(field, value, read(original[key]), reasons.includes(`weak_evidence_basis:${key}`));
            const active = activeKey === key;
            return (
              <li key={key} className={`${key === "vendor" || key === "total_due" ? "@[400px]:col-span-2 " : ""}rounded-lg border px-2 pb-1 pt-2 transition-colors focus-within:border-brand focus-within:ring-2 focus-within:ring-brand/25 ${active ? "border-brand bg-brand-soft/50" : ""}`}>
                <div className="flex items-center justify-between gap-2 px-1.5">
                  <label htmlFor={`field-${key}`} className="text-[13px] text-muted-foreground">{fieldLabel(key)}</label>
                  {field.confidence != null ? (
                    <span className="text-[13px] tabular-nums text-muted-foreground" title="Extraction confidence">
                      {Math.round(field.confidence * 100)}%
                    </span>
                  ) : null}
                </div>
                <input
                  id={`field-${key}`}
                  value={value}
                  placeholder="Not found"
                  readOnly={readOnly || !(key in fields)}
                  onFocus={() => setActiveKey(key)}
                  onChange={(event) => onChange(key, event.target.value)}
                  className="h-8 w-full min-w-0 rounded-md border border-transparent bg-transparent px-1.5 text-[15px] font-semibold outline-none hover:border-input focus-visible:outline-none read-only:hover:border-transparent"
                />
                {/* An ordinary extracted value carries no badge, so exceptions stand out. */}
                <div className="flex flex-wrap items-center gap-1.5 px-1.5 text-[13px] text-muted-foreground empty:hidden">
                  {state.label !== "Extracted" ? <Status tone={state.tone}>{state.label}</Status> : null}
                  {!sharedBasis && field.confidence_basis ? <span>{basisName(field.confidence_basis)}</span> : null}
                  {field.validation_errors?.map((error) => <span key={error} className="text-danger">{reasonText(error)}</span>)}
                  {active && field.source?.text_excerpt ? <span>Read as “{field.source.text_excerpt}”</span> : null}
                </div>
              </li>
            );
          })}
      </ul>
    </div>
  );
}
