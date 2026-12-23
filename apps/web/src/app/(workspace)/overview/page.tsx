"use client";

import { OperationsTabs } from "@/components/dashboard/operations-tabs";
import { OverviewChart } from "@/components/dashboard/overview-chart";
import { SectionCards, Stat } from "@/components/dashboard/section-cards";
import { WorkflowCard } from "@/components/dashboard/workflow-card";
import { useOperations } from "@/components/overview/useOperations";
import { Skeleton } from "@/components/ui/skeleton";
import { groupFindings, isOpen } from "@/lib/findings";
import { reviewState } from "@/lib/present";
import { SHOWCASE_MODE } from "@/showcase/config";

const plural = (count: number, noun: string) => `${count} ${noun}${count === 1 ? "" : "s"}`;

export default function OverviewPage() {
  const { data, unavailable } = useOperations();
  const { documents, exceptions, erp, odoo } = data;

  const labels = documents?.map((doc) => reviewState(doc).label) ?? [];
  const of = (label: string) => labels.filter((item) => item === label).length;
  const attention = of("Needs review") + of("Validation issues") + of("Processing failed");
  const open = exceptions?.filter(isOpen);
  const findings = groupFindings(open ?? []);
  const critical = open?.filter((item) => item.severity === "critical").length ?? 0;
  const runs = new Set(open?.map((item) => item.reconciliation_run_id)).size;
  const invoices = new Set(open?.map((item) => item.supplier_invoice_id));
  const linked = [...invoices].filter((id) => data.linkedInvoices?.includes(id)).length;
  const succeeded = erp?.filter((op) => op.status === "succeeded").length ?? 0;
  const marked = documents?.filter((doc) => doc.status === "duplicate").length ?? 0;
  const summary = data.summaryTotal !== null && data.summaryTotal !== documents?.length ? `; recorded summary counted ${data.summaryTotal}` : "";

  const stats: Stat[] = [
    {
      label: "Documents",
      value: documents?.length,
      badge: { text: `${documents?.filter((doc) => doc.status === "ready").length ?? 0} processed` },
      headline: `${plural(data.duplicateUploads ?? 0, "duplicate upload")} logged`,
      detail: `${plural(marked, "file")} marked Duplicate${summary}`,
      href: "/documents",
    },
    {
      label: "Need a person",
      value: documents ? attention : undefined,
      badge: documents?.length ? { text: `${Math.round((attention / documents.length) * 100)}%`, className: "border-warning/30 bg-warning-soft text-warning" } : undefined,
      headline: `${of("Needs review")} review, ${of("Validation issues")} invalid, ${of("Processing failed")} failed`,
      detail: `${of("Awaiting extraction")} awaiting extraction, ${of("Not reviewed")} not reviewed`,
      href: "/extraction-review",
    },
    {
      label: "Open exceptions",
      value: open?.length,
      badge: { text: `${critical} critical`, className: "border-danger/30 bg-danger-soft text-danger" },
      headline: `${plural(findings.length, "distinct finding")} across ${plural(runs, "run")}`,
      detail: `On ${plural(invoices.size, "invoice")}${data.linkedInvoices && !linked && invoices.size ? ", not linked to a listed document" : ""}`,
      href: "/exceptions",
    },
    {
      label: "ERP waiting",
      value: erp ? erp.filter((op) => op.status === "pending" || op.status === "processing").length : undefined,
      badge: odoo ? { text: `${odoo.reachable ? "Reachable" : "Unreachable"}${SHOWCASE_MODE ? " when recorded" : ""}` } : undefined,
      headline: `${succeeded} of ${plural(erp?.length ?? 0, "draft-bill operation")} succeeded`,
      detail: SHOWCASE_MODE ? "State when recorded; nothing is running now" : "Current outbox",
      href: "/integrations",
    },
  ];

  return (
    <div className="flex flex-col gap-4 lg:gap-5">
      <h1 className="sr-only">Operations overview</h1>
      {unavailable.length ? (
        <p role="alert" className="rounded-md border border-danger/30 bg-danger-soft px-3 py-2 text-sm text-danger">
          Could not load {unavailable.join(", ")}. Your role may not have access, or the API is offline.
        </p>
      ) : null}
      <SectionCards stats={stats} />
      {documents ? (
        <>
          <div className="grid gap-4 lg:gap-5 @5xl/main:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
            <OverviewChart documents={documents} exceptions={open ?? []} />
            <WorkflowCard data={data} />
          </div>
          <OperationsTabs data={data} findings={findings} />
        </>
      ) : (
        <Skeleton className="h-96 w-full rounded-xl" />
      )}
    </div>
  );
}
