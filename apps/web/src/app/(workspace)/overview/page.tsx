"use client";

import { useEffect, useState } from "react";
import { LoadingState } from "@/components/LoadingState";
import { MetricCard } from "@/components/MetricCard";
import { PageHeader } from "@/components/PageHeader";
import { api } from "@/lib/api";

export default function OverviewPage() {
  const [metrics, setMetrics] = useState<Awaited<ReturnType<typeof api.overview>> | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api.overview()
      .then(setMetrics)
      .catch(() => setError("Metrics unavailable for this role or API is offline."));
  }, []);

  const cards = metrics
    ? [
        ["Documents", metrics.documents_total],
        ["Ready", metrics.documents_ready],
        ["In processing", metrics.documents_processing],
        ["Failed", metrics.documents_failed],
        ["Duplicates blocked", metrics.documents_duplicate],
        ["Jobs pending", metrics.jobs_pending],
        ["Jobs running", metrics.jobs_running],
        ["Audit events (24h)", metrics.audit_events_24h],
      ]
    : [];

  return (
    <div>
      <PageHeader title="Overview" subtitle="Tenant document operations at a glance." />
      {error ? <p className="text-[13px] text-[color:var(--danger)] mb-4">{error}</p> : null}
      {!metrics && !error ? <LoadingState label="Loading metrics" /> : null}
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {cards.map(([label, value]) => (
          <MetricCard key={String(label)} label={String(label)} value={value as number} />
        ))}
      </div>
    </div>
  );
}