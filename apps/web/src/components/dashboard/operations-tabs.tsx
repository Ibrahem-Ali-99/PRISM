"use client";

import Link from "next/link";
import { useState } from "react";
import { ColumnDef } from "@tanstack/react-table";
import { EllipsisVertical, FileSearch, FileText } from "lucide-react";
import { DataTable } from "@/components/dashboard/data-table";
import { RecordDrawer } from "@/components/dashboard/record-drawer";
import type { Operations } from "@/components/overview/useOperations";
import { severityTone, Status } from "@/components/prism/Status";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import type { DocumentRow, ErpOperation } from "@/lib/api";
import type { Finding } from "@/lib/findings";
import { displayName, fieldLabel, humanize, money, processingStatus, reasonText, reviewState, when } from "@/lib/present";

type Doc = {
  id: string;
  name: string;
  supplier: string;
  total: number | null;
  processing: ReturnType<typeof processingStatus>;
  review: ReturnType<typeof reviewState>;
  received: string;
  fields: [string, string][];
};

function toDoc(doc: DocumentRow): Doc {
  const fields = (doc.review_payload?.fields ?? {}) as Record<string, { value?: string }>;
  const total = Number(fields.total_due?.value ?? fields.total?.value);
  return {
    id: doc.id,
    name: displayName(doc.filename),
    supplier: fields.vendor?.value ?? "",
    total: Number.isFinite(total) ? total : null,
    processing: processingStatus(doc.status),
    review: reviewState(doc),
    received: doc.created_at,
    fields: Object.entries(fields).map(([key, field]) => [fieldLabel(key), field.value ?? "Missing"]),
  };
}

const TITLE = "block max-w-[190px] truncate text-left font-medium text-brand hover:underline sm:max-w-[320px]";

const DOC_COLUMNS: ColumnDef<Doc>[] = [
  {
    accessorKey: "name",
    header: "Document",
    enableHiding: false,
    cell: ({ row: { original: doc } }) => (
      <>
      <RecordDrawer
        trigger={<button type="button" className={TITLE}>{doc.name}</button>}
        title={doc.name}
        description="Extracted values and what holds this document"
        rows={[
          ["Processing", <Status key="p" tone={doc.processing.tone}>{doc.processing.label}</Status>],
          ["Review", <Status key="r" tone={doc.review.tone}>{doc.review.label}</Status>],
          ["Received", when(doc.received)],
          ...doc.fields,
        ]}
        action={{ href: `/extraction-review/${doc.id}`, label: "Open document review" }}
      >
        {doc.review.reasons.length ? (
          <ul className="list-disc space-y-1 rounded-md bg-warning-soft py-2 pl-7 pr-3 text-warning">
            {doc.review.reasons.map((reason) => <li key={reason}>{reasonText(reason)}</li>)}
          </ul>
        ) : null}
      </RecordDrawer>
      {/* Narrow screens have no room for the Review column, so the state sits under the name. */}
      <span className="mt-1 block sm:hidden"><Status tone={doc.review.tone}>{doc.review.label}</Status></span>
      </>
    ),
  },
  { accessorKey: "supplier", header: "Supplier", meta: { label: "Supplier", className: "hidden sm:table-cell" }, cell: ({ row }) => row.original.supplier || <span className="text-muted-foreground">Not found</span> },
  { accessorKey: "total", header: "Total", meta: { label: "Total", className: "hidden text-right lg:table-cell" }, cell: ({ row }) => <span className="tabular-nums">{money(row.original.total)}</span> },
  { id: "processing", accessorFn: (doc) => doc.processing.label, header: "Processing", meta: { label: "Processing", className: "hidden xl:table-cell" }, cell: ({ row }) => <Status tone={row.original.processing.tone}>{row.original.processing.label}</Status> },
  { id: "review", accessorFn: (doc) => doc.review.label, header: "Review", meta: { label: "Review", className: "hidden sm:table-cell" }, cell: ({ row }) => <Status tone={row.original.review.tone}>{row.original.review.label}</Status> },
  { accessorKey: "received", header: "Received", meta: { label: "Received", className: "hidden 2xl:table-cell" }, cell: ({ row }) => <span className="text-muted-foreground">{when(row.original.received)}</span> },
  {
    id: "actions",
    header: () => <span className="sr-only">Actions</span>,
    enableSorting: false,
    enableHiding: false,
    meta: { className: "w-12" },
    cell: ({ row: { original: doc } }) => (
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button variant="ghost" size="icon" className="size-8" aria-label={`Actions for ${doc.name}`}><EllipsisVertical /></Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end">
          <DropdownMenuItem asChild><Link href={`/extraction-review/${doc.id}`}><FileSearch /> Review extraction</Link></DropdownMenuItem>
          <DropdownMenuItem asChild><Link href={`/documents/${doc.id}`}><FileText /> Document details</Link></DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
    ),
  },
];

const values = (record: Record<string, unknown> | null) =>
  Object.entries(record ?? {}).map(([key, value]) => `${humanize(key)}: ${typeof value === "object" ? JSON.stringify(value) : String(value)}`);

const FINDING_COLUMNS: ColumnDef<Finding>[] = [
  { accessorKey: "severity", header: "Severity", meta: { label: "Severity" }, sortingFn: () => 0, enableSorting: false, cell: ({ row }) => <Status tone={severityTone(row.original.severity)}>{humanize(row.original.severity)}</Status> },
  {
    accessorKey: "message",
    header: "Finding",
    enableHiding: false,
    meta: { className: "whitespace-normal" },
    cell: ({ row: { original: finding } }) => (
      <RecordDrawer
        trigger={<button type="button" className="text-left font-medium text-brand hover:underline">{finding.message}</button>}
        title={finding.message}
        description={`Reported by ${finding.runs} reconciliation run${finding.runs === 1 ? "" : "s"}`}
        rows={[
          ["Reason", humanize(finding.reason)],
          ["Line", finding.line === null ? "Whole invoice" : finding.line + 1],
          ["Status", humanize(finding.latest.workflow_status)],
          ["Expected", values(finding.latest.expected_values).join(", ") || "Not available"],
          ["Observed", values(finding.latest.observed_values).join(", ") || "Not available"],
          ["Last reported", when(finding.latest.created_at)],
        ]}
        action={{ href: "/exceptions", label: "Open exceptions" }}
      />
    ),
  },
  { id: "reason", accessorFn: (f) => humanize(f.reason), header: "Reason", meta: { label: "Reason", className: "hidden md:table-cell" } },
  { id: "line", accessorFn: (f) => (f.line === null ? 0 : f.line + 1), header: "Line", meta: { label: "Line", className: "hidden sm:table-cell" }, cell: ({ row }) => (row.original.line === null ? "All" : row.original.line + 1) },
  { accessorKey: "runs", header: "Runs", meta: { label: "Runs", className: "text-right" }, cell: ({ row }) => <Badge variant="secondary" className="tabular-nums">{row.original.runs}</Badge> },
];

const ERP_COLUMNS: ColumnDef<ErpOperation>[] = [
  { id: "status", accessorFn: (op) => humanize(op.status), header: "Status", meta: { label: "Status" }, cell: ({ row }) => <Status tone={row.original.status === "succeeded" ? "success" : row.original.status === "failed" ? "danger" : "neutral"}>{humanize(row.original.status)}</Status> },
  { id: "type", accessorFn: (op) => humanize(op.operation_type), header: "Operation", enableHiding: false },
  { id: "erp", accessorFn: (op) => op.erp_external_id ?? "", header: "ERP record", meta: { label: "ERP record", className: "hidden md:table-cell" }, cell: ({ row }) => <span className="font-mono text-[13px]">{row.original.erp_external_id ?? "Not created"}</span> },
  { id: "authorized", accessorFn: (op) => (op.sync_authorized_at ? "Yes" : op.attempts > 0 ? "Not available" : "No"), header: "Authorized", meta: { label: "Authorized" } },
  { accessorKey: "attempts", header: "Attempts", meta: { label: "Attempts", className: "hidden text-right sm:table-cell" } },
  { accessorKey: "created_at", header: "Created", meta: { label: "Created", className: "hidden lg:table-cell" }, cell: ({ row }) => <span className="text-muted-foreground">{when(row.original.created_at)}</span> },
];

type Event = NonNullable<Operations["audit"]>[number];

const FILTERS = { all: "All review states", attention: "Needs a person", clear: "No issues flagged", other: "Not reviewed yet" };

/** dashboard-01's tabbed table, with one tab for each record type. */
export function OperationsTabs({ data, findings }: { data: Operations; findings: Finding[] }) {
  const [filter, setFilter] = useState<keyof typeof FILTERS>("all");
  const docs = (data.documents ?? []).map(toDoc);
  const names = new Map(docs.map((doc) => [doc.id, doc.name]));
  const shown = docs.filter((doc) => {
    const attention = doc.review.tone === "warning" || doc.review.tone === "danger";
    return filter === "all" ? true : filter === "attention" ? attention : filter === "clear" ? doc.review.tone === "success" : !attention && doc.review.tone !== "success";
  });
  const events: ColumnDef<Event>[] = [
    { id: "action", accessorFn: (e) => humanize(e.action.replace(".", " ")), header: "Event", enableHiding: false },
    {
      id: "record",
      accessorFn: (e) => names.get(e.resource_id) ?? humanize(e.resource_type),
      header: "Record",
      meta: { label: "Record" },
      cell: ({ row, getValue }) => names.has(row.original.resource_id)
        ? <Link href={`/extraction-review/${row.original.resource_id}`} className={TITLE}>{getValue<string>()}</Link>
        : getValue<string>(),
    },
    { accessorKey: "created_at", header: "Time", meta: { label: "Time" }, cell: ({ row }) => <span className="text-muted-foreground">{when(row.original.created_at)}</span> },
  ];
  const tabs = [
    ["documents", "Documents", docs.length],
    ["exceptions", "Exceptions", findings.length],
    ["erp", "ERP operations", data.erp?.length ?? 0],
    ["activity", "Activity", data.audit?.length ?? 0],
  ] as const;

  return (
    <Tabs defaultValue="documents" className="gap-3">
      <TabsList className="h-auto! w-full flex-wrap justify-start sm:w-fit">
        {tabs.map(([value, label, total]) => (
          <TabsTrigger key={value} value={value} className="flex-none px-3">
            {label} <Badge variant="secondary" className="rounded-full px-1.5 tabular-nums">{total}</Badge>
          </TabsTrigger>
        ))}
      </TabsList>
      <TabsContent value="documents">
        <DataTable
          columns={DOC_COLUMNS}
          data={shown}
          noun="documents"
          search={(doc) => `${doc.name} ${doc.supplier}`}
          initialSort={[{ id: "received", desc: true }]}
          toolbar={
            <Select value={filter} onValueChange={(value) => setFilter(value as keyof typeof FILTERS)}>
              <SelectTrigger className="w-48 bg-card" aria-label="Review state filter"><SelectValue /></SelectTrigger>
              <SelectContent>
                {Object.entries(FILTERS).map(([value, label]) => <SelectItem key={value} value={value}>{label}</SelectItem>)}
              </SelectContent>
            </Select>
          }
        />
      </TabsContent>
      <TabsContent value="exceptions">
        <DataTable columns={FINDING_COLUMNS} data={findings} noun="findings" search={(f) => `${f.message} ${humanize(f.reason)}`} />
      </TabsContent>
      <TabsContent value="erp">
        <DataTable columns={ERP_COLUMNS} data={data.erp ?? []} noun="operations" initialSort={[{ id: "created_at", desc: true }]} />
      </TabsContent>
      <TabsContent value="activity">
        <DataTable columns={events} data={data.audit ?? []} noun="events" initialSort={[{ id: "created_at", desc: true }]} />
      </TabsContent>
    </Tabs>
  );
}
