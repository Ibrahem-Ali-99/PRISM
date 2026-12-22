"use client";

import { useEffect, useState } from "react";
import { LoadingState } from "@/components/LoadingState";
import { MetricCard } from "@/components/MetricCard";
import { PageHeader } from "@/components/PageHeader";
import { ValidationSummary } from "@/components/ValidationSummary";
import { api } from "@/lib/api";

export default function AnalyticsPage() {
  const [lab, setLab] = useState<Record<string, unknown> | null>(null);
  const [ops, setOps] = useState<Record<string, unknown> | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    Promise.all([api.benchmarkLab(), api.healthOperations()])
      .then(([l, h]) => {
        setLab(l as Record<string, unknown>);
        setOps(h as Record<string, unknown>);
      })
      .catch(() => setError("Benchmark artifacts unavailable. Mount experiments/output in the API container."));
  }, []);

  const summaries = (lab?.summaries ?? {}) as Record<string, Record<string, unknown>>;
  const ready5d = summaries.phase5d_readiness;
  const sealed5d = summaries.phase5d_sealed;
  const sealedAgg = sealed5d?.aggregate as Record<string, number> | undefined;
  const digital = sealed5d?.by_format as Record<string, Record<string, number>> | undefined;

  return (
    <div className="space-y-6">
      <PageHeader title="Analytics" subtitle="Verified metrics from experiments/output artifacts." />
      {error ? <p className="text-[13px] text-[color:var(--danger)]">{error}</p> : null}
      {!lab && !error ? <LoadingState label="Loading benchmarks" /> : null}

      <ValidationSummary />

      <section>
        <h2 className="text-[12px] uppercase tracking-[0.06em] text-[color:var(--text-muted)] mb-3">Operations</h2>
        <div className="grid gap-3 sm:grid-cols-3">
          <MetricCard label="Redis" value={ops?.redis_ok ? "OK" : "Down"} />
          <MetricCard label="Celery workers" value={String(ops?.celery_workers ?? "—")} />
          <MetricCard label="Async ready" value={ops?.async_ready ? "Yes" : "No"} />
        </div>
      </section>

      <section>
        <h2 className="text-[12px] uppercase tracking-[0.06em] text-[color:var(--text-muted)] mb-3">
          Superseded: Phase 5D readiness (published build)
        </h2>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <MetricCard
            label="Incorrect auto-ready (header fields)"
            value={ready5d?.incorrect_automatic_readiness != null ? String(ready5d.incorrect_automatic_readiness) : "—"}
          />
          <MetricCard
            label="Eligible automation"
            value={
              ready5d?.automation_coverage_eligible != null
                ? `${(Number(ready5d.automation_coverage_eligible) * 100).toFixed(1)}%`
                : "—"
            }
          />
          <MetricCard
            label="All-doc automation"
            value={
              ready5d?.automation_coverage_all != null
                ? `${(Number(ready5d.automation_coverage_all) * 100).toFixed(1)}%`
                : "—"
            }
          />
          <MetricCard
            label="Eligible invoices (n)"
            value={ready5d?.operationally_eligible_invoices != null ? String(ready5d.operationally_eligible_invoices) : "—"}
          />
        </div>
      </section>

      <section>
        <h2 className="text-[12px] uppercase tracking-[0.06em] text-[color:var(--text-muted)] mb-3">
          Superseded: Phase 5D sealed extraction (header fields, n=80)
        </h2>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <MetricCard label="Aggregate critical F1" value={sealedAgg?.critical_field_f1 ?? "—"} />
          <MetricCard label="Digital PDF F1" value={digital?.digital_pdf?.critical_field_f1 ?? "—"} />
          <MetricCard label="Synthetic scan F1" value={digital?.synthetic_scan_png?.critical_field_f1 ?? "—"} />
          <MetricCard label="Mean latency (ms)" value={sealedAgg?.mean_latency_ms ?? "—"} />
        </div>
      </section>

      <p className="text-[11px] text-[color:var(--text-muted)]">{String(lab?.note ?? "")}</p>
    </div>
  );
}