"use client";

import Link from "next/link";
import { BENCHMARK_HEADLINES } from "@/components/evaluation/benchmark";
import { AlertTriangle } from "lucide-react";
import { useEffect, useState } from "react";
import { useOperations } from "@/components/overview/useOperations";
import { Breakdown, BreakdownRow, reviewStateRows, tally } from "@/components/prism/Breakdown";
import { EmptyNote } from "@/components/prism/Panel";
import { Button } from "@/components/ui/button";
import { Heading, StatStrip } from "@/components/workspace/layout";
import { Block, Facts, Notice } from "@/components/workspace/parts";
import { api } from "@/lib/api";
import { humanize, processingStatus, type Tone } from "@/lib/present";
import { SHOWCASE_MODE } from "@/showcase/config";

type Health = Awaited<ReturnType<typeof api.healthOperations>>;

const erpTone = (status: string): Tone =>
  status === "succeeded" ? "success" : status === "failed" ? "danger" : status === "processing" ? "info" : "warning";

function Distribution({ rows, loaded, label }: { rows: BreakdownRow[]; loaded: boolean; label: string }) {
  if (!loaded) return <EmptyNote>Loading…</EmptyNote>;
  if (!rows.length) return <EmptyNote>Nothing to show.</EmptyNote>;
  return <Breakdown className="px-4 py-2" label={label} rows={rows} total={rows.reduce((sum, row) => sum + row.count, 0)} />;
}

export default function AnalyticsPage() {
  const [health, setHealth] = useState<Health | null>(null);
  const [error, setError] = useState("");
  const { data } = useOperations();

  useEffect(() => {
    api.healthOperations().then(setHealth).catch(() => setError("Operational status unavailable."));
  }, []);

  const documents = data.documents ?? [];

  return (
    <div className="space-y-4">
      <Heading title="Analytics" description="Where the documents in this workspace are, and the state of the processing services." />
      {error ? <Notice tone="danger">{error}</Notice> : null}
      <StatStrip
        label="Processing services"
        items={[
          { label: "Queue (Redis)", value: health ? (health.redis_ok ? "OK" : "Down") : "–", tone: health && !health.redis_ok ? "danger" : undefined, hint: health?.redis_error ?? (SHOWCASE_MODE ? "Sample status, not live" : undefined) },
          { label: "Background workers", value: health?.celery_workers ?? "–", hint: health?.celery_error ?? (SHOWCASE_MODE ? "Sample status, not live" : undefined) },
          { label: "Asynchronous processing", value: health ? (health.async_ready ? "Ready" : "Not ready") : "–", tone: health && !health.async_ready ? "warning" : undefined, hint: SHOWCASE_MODE ? "Sample status, not live" : undefined },
        ]}
      />
      <div className="grid items-start gap-4 @[900px]/main:grid-cols-2">
        <Block title="Documents by processing status">
          <Distribution
            label="Documents by processing status"
            loaded={Boolean(data.documents)}
            rows={tally(documents, (doc) => doc.status).map(([status, count]) => ({ ...processingStatus(status), count }))}
          />
        </Block>
        <Block title="Documents by review state">
          <Distribution label="Documents by review state" loaded={Boolean(data.documents)} rows={reviewStateRows(documents)} />
        </Block>
        <Block title="Exception records by reason">
          <Distribution
            label="Exception records by reason"
            loaded={Boolean(data.exceptions)}
            rows={tally(data.exceptions ?? [], (item) => humanize(item.reason_code)).map(([label, count]) => ({ label, count, tone: "neutral", Icon: AlertTriangle }))}
          />
        </Block>
        <Block title="ERP operations by status">
          <Distribution
            label="ERP operations by status"
            loaded={Boolean(data.erp)}
            rows={tally(data.erp ?? [], (op) => op.status).map(([status, count]) => ({ label: humanize(status), count, tone: erpTone(status) }))}
          />
        </Block>
      </div>
      <Block title="500-invoice benchmark" note="Test invoices on two supplier layouts." actions={<Button asChild size="sm" variant="outline"><Link href="/evaluation-lab">Open Evaluation Lab</Link></Button>}>
        <div className="px-4 py-1">
          <Facts rows={BENCHMARK_HEADLINES.map((item) => [item.label, item.figure])} />
        </div>
      </Block>
    </div>
  );
}
