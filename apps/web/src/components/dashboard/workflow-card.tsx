"use client";

import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Separator } from "@/components/ui/separator";
import type { Operations } from "@/components/overview/useOperations";
import { humanize } from "@/lib/present";
import { SHOWCASE_MODE } from "@/showcase/config";

function tally(values: string[]) {
  const totals = new Map<string, number>();
  values.forEach((value) => totals.set(value, (totals.get(value) ?? 0) + 1));
  return [...totals].sort((a, b) => b[1] - a[1]);
}

function Rows({ title, rows }: { title: string; rows: [string, React.ReactNode][] }) {
  return (
    <div>
      <h3 className="mb-1.5 text-sm font-medium text-muted-foreground">{title}</h3>
      <dl className="space-y-1 text-sm">
        {rows.map(([name, value]) => (
          <div key={name} className="flex items-center justify-between gap-3">
            <dt>{name}</dt>
            <dd className="font-medium tabular-nums">{value}</dd>
          </div>
        ))}
        {!rows.length ? <p className="text-muted-foreground">None recorded.</p> : null}
      </dl>
    </div>
  );
}

export function WorkflowCard({ data }: { data: Operations }) {
  const { odoo } = data;
  return (
    <Card className="min-w-0 gap-4 py-5 shadow-xs">
      <CardHeader className="px-5">
        <CardTitle>Matching, approval and ERP</CardTitle>
        <CardDescription>{SHOWCASE_MODE ? "Recorded before the reconciliation fixes" : "Latest results"}</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-3.5 px-5">
        <Rows title="Latest reconciliation per document" rows={tally(Object.values(data.outcomes ?? {})).map(([k, v]) => [humanize(k), v])} />
        <Separator />
        <Rows title="Approval requests" rows={tally((data.approvals ?? []).map((a) => a.status)).map(([k, v]) => [humanize(k), v])} />
        <Separator />
        <Rows
          title="Odoo"
          rows={odoo ? [
            ["Connection", (
              <Badge key="c" variant="outline" className={odoo.reachable ? "border-success/30 bg-success-soft text-success" : "border-danger/30 bg-danger-soft text-danger"}>
                {odoo.reachable ? (SHOWCASE_MODE ? "Reachable when recorded" : "Reachable") : "Unreachable"}
              </Badge>
            )],
            ["Catalogue sync", odoo.catalog ? humanize(odoo.catalog) : "Not run"],
            ["Purchase sync", odoo.purchases ? humanize(odoo.purchases) : "Not run"],
          ] : []}
        />
      </CardContent>
    </Card>
  );
}
