"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { Status, severityTone } from "@/components/prism/Status";
import { EmptyNote } from "@/components/prism/Panel";
import { Button } from "@/components/ui/button";
import { Chips, Heading, SearchField, SplitView, StatStrip } from "@/components/workspace/layout";
import { ListRow, Notice } from "@/components/workspace/parts";
import { useInvoiceIndex, type InvoiceRef } from "@/hooks/useInvoiceIndex";
import { api, ReconException } from "@/lib/api";
import { Finding, groupFindings, isOpen } from "@/lib/findings";
import { humanize, when } from "@/lib/present";
import { writeControlProps } from "@/showcase/config";

const SEVERITIES = ["critical", "high", "medium", "low"];
const STATUSES = ["open", "assigned", "resolved", "dismissed"];

/** The two sides of a discrepancy, one row per recorded key. */
function Evidence({ expected, observed }: { expected: Record<string, unknown> | null; observed: Record<string, unknown> | null }) {
  const sides: [string, Record<string, unknown> | null][] = [["Expected", expected], ["Observed", observed]];
  if (!expected && !observed) return <p className="text-[12.5px] text-muted-foreground">No expected or observed values were recorded for this finding.</p>;
  return (
    <div className="grid grid-cols-2 gap-2">
      {sides.map(([title, values]) => (
        <div key={title} className={`min-w-0 rounded-md border p-2.5 ${title === "Observed" ? "border-danger/25 bg-danger-soft" : "bg-muted/50"}`}>
          <p className="text-[12px] text-muted-foreground">{title}</p>
          {values ? (
            Object.entries(values).map(([key, value]) => (
              <p key={key} className="mt-1">
                <span className="block text-[16px] font-semibold break-all tabular-nums">{typeof value === "object" ? JSON.stringify(value) : String(value)}</span>
                <span className="text-[12px] text-muted-foreground">{humanize(key)}</span>
              </p>
            ))
          ) : (
            <p className="mt-1 text-[13px]">Not recorded</p>
          )}
        </div>
      ))}
    </div>
  );
}

function Detail({ finding, occurrences, invoice, onResolve }: {
  finding: Finding;
  occurrences: ReconException[];
  invoice: InvoiceRef | undefined;
  onResolve: (id: string, note: string) => Promise<void>;
}) {
  const [targetId, setTargetId] = useState(finding.latest.id);
  const [note, setNote] = useState("");
  const target = occurrences.find((item) => item.id === targetId) ?? finding.latest;
  return (
    <div className="space-y-4 p-4">
      <div className="space-y-1.5">
        <div className="flex flex-wrap gap-1.5">
          <Status tone={severityTone(finding.severity)}>{humanize(finding.severity)}</Status>
          <Status tone="neutral">{humanize(target.workflow_status)}</Status>
        </div>
        <h2 className="text-[16px] font-semibold">{humanize(finding.reason)}</h2>
        <p className="text-[13px]">{finding.message}</p>
        <p className="text-[12.5px] text-muted-foreground">
          {finding.line === null ? "Whole invoice" : `Invoice line ${finding.line + 1}`} ·{" "}
          {invoice ? (
            <Link className="text-brand hover:underline" href={`/extraction-review/${invoice.document.id}`}>Invoice {invoice.number}</Link>
          ) : (
            <span title={finding.invoiceId}>invoice <span className="font-mono">{finding.invoiceId.slice(0, 8)}</span>, not linked to a listed document</span>
          )}
        </p>
      </div>
      <Evidence expected={target.expected_values} observed={target.observed_values} />
      <div>
        <h3 className="mb-1 text-[13px] font-semibold">Reported by {finding.runs} reconciliation {finding.runs === 1 ? "run" : "runs"}</h3>
        <ul className="max-h-44 divide-y overflow-y-auto rounded-md border">
          {occurrences.map((item) => (
            <ListRow key={item.id} selected={item.id === target.id} onSelect={() => setTargetId(item.id)} className="!px-3 !py-1.5">
              <span className="flex justify-between gap-2 text-[12.5px]">
                <span>Run <span className="font-mono">{item.reconciliation_run_id.slice(0, 8)}</span>, {humanize(item.workflow_status).toLowerCase()}</span>
                <span className="text-muted-foreground tabular-nums">{when(item.created_at)}</span>
              </span>
            </ListRow>
          ))}
        </ul>
      </div>
      <form
        className="space-y-2 border-t pt-3"
        onSubmit={(event) => {
          event.preventDefault();
          onResolve(target.id, note);
        }}
      >
        <label className="block text-[13px] font-semibold">
          Resolution note
          <textarea
            {...writeControlProps}
            value={note}
            onChange={(event) => setNote(event.target.value)}
            placeholder="What was checked and what was decided"
            rows={3}
            className="mt-1 w-full rounded-md border bg-card p-2 text-[13px] font-normal"
          />
        </label>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p className="text-[12px] text-muted-foreground">Resolves the selected run&apos;s record only.</p>
          <Button type="submit" size="sm" {...writeControlProps} disabled={writeControlProps.disabled || !isOpen(target)}>Mark resolved</Button>
        </div>
      </form>
    </div>
  );
}

export default function ExceptionsPage() {
  const [items, setItems] = useState<ReconException[] | null>(null);
  const [severity, setSeverity] = useState("");
  const [status, setStatus] = useState("");
  const [reason, setReason] = useState("");
  const [q, setQ] = useState("");
  const [selectedKey, setSelectedKey] = useState<string | null>(null);
  const [open, setOpen] = useState(false);
  const [message, setMessage] = useState<{ text: string; tone: "info" | "danger" } | null>(null);
  const invoices = useInvoiceIndex();

  const load = useCallback(async () => setItems(await api.exceptions()), []);

  useEffect(() => {
    load().catch(() => setMessage({ text: "Failed to load exceptions.", tone: "danger" }));
  }, [load]);

  async function resolve(id: string, note: string) {
    try {
      await api.resolveException(id, note || "Resolved in workspace");
      setMessage({ text: "Exception resolved.", tone: "info" });
      setOpen(false);
      await load();
    } catch {
      setMessage({ text: "Resolve failed.", tone: "danger" });
    }
  }

  const all = items ?? [];
  const byStatus = all.filter((item) => !status || item.workflow_status === status);
  const bySeverity = byStatus.filter((item) => !severity || item.severity === severity);
  const needle = q.toLowerCase();
  const filtered = bySeverity.filter(
    (item) => (!reason || item.reason_code === reason) && (!needle || `${item.message} ${humanize(item.reason_code)}`.toLowerCase().includes(needle)),
  );
  const findings = groupFindings(filtered);
  const selected = findings.find((finding) => finding.key === selectedKey) ?? findings[0];
  const sameAs = (finding: Finding) =>
    filtered
      .filter((item) => item.supplier_invoice_id === finding.invoiceId && item.reason_code === finding.reason && item.line_index === finding.line && item.severity === finding.severity && item.message === finding.message)
      .sort((a, b) => b.created_at.localeCompare(a.created_at));
  const reasons = [...new Set(bySeverity.map((item) => item.reason_code))];

  return (
    <div className="space-y-4">
      <Heading title="Exceptions" description="Differences found by reconciliation, grouped so a repeated run does not look like a new problem." />
      {message ? <Notice tone={message.tone}>{message.text}</Notice> : null}
      <StatStrip
        label="Records by severity"
        items={SEVERITIES.map((level) => {
          const records = byStatus.filter((item) => item.severity === level);
          return {
            label: humanize(level),
            value: items ? records.length : "–",
            hint: `${groupFindings(records).length} distinct`,
            tone: records.length && level === "critical" ? ("danger" as const) : undefined,
            active: severity === level,
            onClick: () => setSeverity(severity === level ? "" : level),
          };
        })}
      />
      <div className="flex flex-wrap items-center justify-between gap-2">
        <Chips
          label="Workflow status"
          value={status}
          onChange={setStatus}
          options={[{ value: "", label: "Any status" }, ...STATUSES.map((value) => ({ value, label: humanize(value), count: all.filter((item) => item.workflow_status === value).length }))]}
        />
        <SearchField value={q} onChange={setQ} label="Search findings" />
      </div>
      {reasons.length > 1 || reason ? (
        <Chips
          label="Reason"
          value={reason}
          onChange={setReason}
          options={[{ value: "", label: "All reasons" }, ...reasons.map((value) => ({ value, label: humanize(value), count: bySeverity.filter((item) => item.reason_code === value).length }))]}
        />
      ) : null}
      <SplitView
        title="Finding"
        open={open}
        onOpenChange={setOpen}
        list={
          <div className="space-y-3">
            {!items ? <EmptyNote>Loading exceptions…</EmptyNote> : null}
            {items && !findings.length ? (
              <div className="rounded-lg border bg-card"><EmptyNote>{all.length ? "No findings match these filters." : "No exceptions. Run reconciliation on an invoice to generate findings."}</EmptyNote></div>
            ) : null}
            {SEVERITIES.map((level) => {
              const group = findings.filter((finding) => finding.severity === level);
              if (!group.length) return null;
              return (
                <section key={level} aria-label={`${humanize(level)} findings`} className="overflow-hidden rounded-lg border bg-card shadow-(--shadow)">
                  <h2 className={`border-b px-4 py-2 text-[13px] font-semibold ${level === "critical" ? "bg-danger-soft text-danger" : "bg-warning-soft text-warning"}`}>
                    {humanize(level)}, {group.length} {group.length === 1 ? "finding" : "findings"}
                  </h2>
                  <ul className="divide-y">
                    {group.map((finding) => (
                      <ListRow key={finding.key} selected={finding.key === selected?.key} onSelect={() => { setSelectedKey(finding.key); setOpen(true); }}>
                        <span className="flex items-start justify-between gap-3">
                          <span className="min-w-0">
                            <span className="block text-[13.5px] font-medium">{humanize(finding.reason)}</span>
                            <span className="block text-[12.5px] text-muted-foreground">
                              {finding.line === null ? "Whole invoice" : `Line ${finding.line + 1}`}. {finding.message}
                            </span>
                          </span>
                          <span className="shrink-0 text-right text-[12px] text-muted-foreground tabular-nums">
                            {finding.runs} {finding.runs === 1 ? "run" : "runs"}
                            <span className="block">{humanize(finding.latest.workflow_status)}</span>
                          </span>
                        </span>
                      </ListRow>
                    ))}
                  </ul>
                </section>
              );
            })}
          </div>
        }
        detail={
          selected ? (
            <Detail key={selected.key} finding={selected} occurrences={sameAs(selected)} invoice={invoices[selected.invoiceId]} onResolve={resolve} />
          ) : (
            <EmptyNote>Select a finding.</EmptyNote>
          )
        }
      />
    </div>
  );
}
