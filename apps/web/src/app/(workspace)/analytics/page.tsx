"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { percent, useValidationSummary } from "@/components/evaluation/summary";
import { useOperations } from "@/components/overview/useOperations";
import { EmptyNote } from "@/components/prism/Panel";
import { Button } from "@/components/ui/button";
import { Heading, StatStrip } from "@/components/workspace/layout";
import { Block, Facts, Notice } from "@/components/workspace/parts";
import { api } from "@/lib/api";
import { humanize, processingStatus, reviewState } from "@/lib/present";
import { SHOWCASE_MODE } from "@/showcase/config";

type Health = Awaited<ReturnType<typeof api.healthOperations>>;

function tally<T>(rows: T[], key: (row: T) => string): [string, number][] {
  const counts = new Map<string, number>();
  for (const row of rows) counts.set(key(row), (counts.get(key(row)) ?? 0) + 1);
  return [...counts].sort((a, b) => b[1] - a[1]);
}

/** Counts as labelled bars: every value is written out, so the bar only aids comparison. */
function Distribution({ rows, loaded }: { rows: [string, number][]; loaded: boolean }) {
  if (!loaded) return <EmptyNote>Loading…</EmptyNote>;
  if (!rows.length) return <EmptyNote>Nothing recorded.</EmptyNote>;
  const max = Math.max(...rows.map(([, count]) => count));
  return (
    <dl className="space-y-2 px-4 py-3">
      {rows.map(([label, count]) => (
        <div key={label} className="grid grid-cols-[minmax(0,150px)_1fr_32px] items-center gap-3 text-[13px]">
          <dt className="truncate" title={label}>{label}</dt>
          <dd aria-hidden="true" className="h-2.5 rounded-sm bg-muted"><div className="h-2.5 rounded-sm bg-(--chart-1)" style={{ width: `${(count / max) * 100}%` }} /></dd>
          <dd className="text-right font-semibold tabular-nums">{count}</dd>
        </div>
      ))}
    </dl>
  );
}

export default function AnalyticsPage() {
  const [health, setHealth] = useState<Health | null>(null);
  const [error, setError] = useState("");
  const { data } = useOperations();
  const { summary, failed } = useValidationSummary();

  useEffect(() => {
    api.healthOperations().then(setHealth).catch(() => setError("Operational status unavailable."));
  }, []);

  const documents = data.documents ?? [];

  return (
    <div className="space-y-4">
      <Heading title="Analytics" description={SHOWCASE_MODE
        ? "Where the documents in this workspace are, and what the processing services reported when the demo was recorded."
        : "Where the documents in this workspace are, and whether the processing services are up."} />
      {error ? <Notice tone="danger">{error}</Notice> : null}
      {SHOWCASE_MODE ? <Notice tone="warning">Processing service values were recorded with the demo data. They are not live.</Notice> : null}
      <StatStrip
        label="Processing services"
        items={[
          { label: "Queue (Redis)", value: health ? (health.redis_ok ? "OK" : "Down") : "–", tone: health && !health.redis_ok ? "danger" : undefined, hint: health?.redis_error ?? (SHOWCASE_MODE ? "Recorded, not live" : undefined) },
          { label: "Background workers", value: health?.celery_workers ?? "–", hint: health?.celery_error ?? (SHOWCASE_MODE ? "Recorded, not live" : undefined) },
          { label: "Asynchronous processing", value: health ? (health.async_ready ? "Ready" : "Not ready") : "–", tone: health && !health.async_ready ? "warning" : undefined, hint: SHOWCASE_MODE ? "Recorded, not live" : undefined },
        ]}
      />
      <div className="grid items-start gap-4 @[900px]/main:grid-cols-2">
        <Block title="Documents by processing status">
          <Distribution loaded={Boolean(data.documents)} rows={tally(documents, (doc) => processingStatus(doc.status).label)} />
        </Block>
        <Block title="Documents by review state">
          <Distribution loaded={Boolean(data.documents)} rows={tally(documents, (doc) => reviewState(doc).label)} />
        </Block>
        <Block title="Exception records by reason">
          <Distribution loaded={Boolean(data.exceptions)} rows={tally(data.exceptions ?? [], (item) => humanize(item.reason_code))} />
        </Block>
        <Block title="ERP operations by status">
          <Distribution loaded={Boolean(data.erp)} rows={tally(data.erp ?? [], (op) => humanize(op.status))} />
        </Block>
      </div>
      <Block title="Validation on unseen data" note="Code before the fixes, synthetic documents." actions={<Button asChild size="sm" variant="outline"><Link href="/evaluation-lab">Open Evaluation Lab</Link></Button>}>
        {failed ? <EmptyNote>Validation summary unavailable.</EmptyNote> : null}
        {summary ? (
          <div className="space-y-2 px-4 py-3">
            <p className="text-[13px] font-medium text-danger">{summary.release_status}</p>
            {summary.independent_frozen.map((cohort) => (
              <div key={cohort.label}>
                <p className="text-[13px] font-medium">{cohort.label}</p>
                <Facts
                  rows={[
                    ["Line items read (F1)", percent(cohort.digital_pdf.line_cells.f1)],
                    ["Wrong invoices marked ready", cohort.incorrect_automatic_readiness.rate === null ? "None were marked ready" : `${cohort.incorrect_automatic_readiness.numerator} of ${cohort.incorrect_automatic_readiness.denominator}`],
                  ]}
                />
              </div>
            ))}
          </div>
        ) : null}
      </Block>
    </div>
  );
}
