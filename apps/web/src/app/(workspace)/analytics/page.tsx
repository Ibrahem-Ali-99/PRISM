"use client";

import { useEffect, useState } from "react";
import { LoadingState } from "@/components/LoadingState";
import { MetricCard } from "@/components/MetricCard";
import { PageHeader } from "@/components/PageHeader";
import { ValidationSummary } from "@/components/ValidationSummary";
import { api } from "@/lib/api";

export default function AnalyticsPage() {
  const [ops, setOps] = useState<Record<string, unknown> | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api
      .healthOperations()
      .then((health) => setOps(health as Record<string, unknown>))
      .catch(() => setError("Operational status unavailable."));
  }, []);

  return (
    <div className="space-y-6">
      <PageHeader title="Analytics" subtitle="Validation results and operational status." />
      {error ? <p className="text-[13px] text-[color:var(--danger)]">{error}</p> : null}
      {!ops && !error ? <LoadingState label="Loading status" /> : null}

      <ValidationSummary />

      <section>
        <h2 className="text-[12px] uppercase tracking-[0.06em] text-[color:var(--text-muted)] mb-3">Operations</h2>
        <div className="grid gap-3 sm:grid-cols-3">
          <MetricCard label="Redis" value={ops?.redis_ok ? "OK" : "Down"} />
          <MetricCard label="Celery workers" value={String(ops?.celery_workers ?? "—")} />
          <MetricCard label="Async ready" value={ops?.async_ready ? "Yes" : "No"} />
        </div>
      </section>

    </div>
  );
}