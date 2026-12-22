"use client";

import { useEffect, useState } from "react";
import { PageHeader } from "@/components/PageHeader";
import { ValidationSummary } from "@/components/ValidationSummary";
import { api } from "@/lib/api";
import { isShowcaseClient } from "@/showcase/config";

async function tryBenchmarkArtifact(key: string): Promise<Record<string, unknown> | null> {
  try {
    return await api.benchmarkArtifact(key);
  } catch {
    return null;
  }
}

function summaryRecord(
  summaries: Record<string, unknown>,
  key: string,
): Record<string, unknown> | null {
  const value = summaries[key];
  return value && typeof value === "object" ? (value as Record<string, unknown>) : null;
}

export default function EvaluationLabPage() {
  const showcase = isShowcaseClient();
  const [lab, setLab] = useState<Awaited<ReturnType<typeof api.benchmarkLab>> | null>(null);
  const [held, setHeld] = useState<Record<string, unknown> | null>(null);
  const [sealed, setSealed] = useState<Record<string, unknown> | null>(null);
  const [message, setMessage] = useState("");

  useEffect(() => {
    api
      .benchmarkLab()
      .then(async (summary) => {
        setLab(summary);
        const summaries = (summary.summaries ?? {}) as Record<string, unknown>;
        const avail = summary.artifacts_available ?? {};

        setHeld(
          summaryRecord(summaries, "phase5_held_out") ??
            (avail.phase5_held_out ? await tryBenchmarkArtifact("phase5_held_out") : null),
        );
        setSealed(
          summaryRecord(summaries, "phase5b_sealed") ??
            (avail.phase5b_sealed ? await tryBenchmarkArtifact("phase5b_sealed") : null),
        );
      })
      .catch(() => {
        if (!showcase) setMessage("Run Phase 5 benchmark scripts and ensure API can read experiments/output.");
      });
  }, [showcase]);

  const mv = held?.manifest_verification as Record<string, Record<string, number>> | undefined;
  const matching = held?.matching as Record<string, Record<string, unknown>> | undefined;
  const recon = held?.reconciliation as Record<string, unknown> | undefined;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Evaluation Lab"
        subtitle={
          showcase
            ? "Current validation results on synthetic data."
            : "Frozen cohort results from experiments/output."
        }
      />
      {message ? <p className="text-sm text-amber-800">{message}</p> : null}
      <ValidationSummary />
      {showcase ? null : (
        <>
      <div className="prism-card p-4 text-sm">
        <h3 className="font-medium">Manifest verification</h3>
        {mv ? (
          <pre className="mt-2 overflow-auto rounded bg-[var(--background)] p-2 text-xs">
            {JSON.stringify(mv, null, 2)}
          </pre>
        ) : (
          <p className="text-[var(--muted)]">Held-out manifest verification not available in this view.</p>
        )}
      </div>
      <div className="prism-card p-4 text-sm">
        <h3 className="font-medium">Phase 5B sealed cohort (diagnostic)</h3>
        {sealed ? (
          <pre className="mt-2 max-h-72 overflow-auto rounded bg-[var(--background)] p-2 text-xs">
            {JSON.stringify(sealed, null, 2)}
          </pre>
        ) : (
          <p className="text-[var(--muted)]">Phase 5B sealed diagnostic summary not available.</p>
        )}
      </div>
      <div className="prism-card grid gap-4 p-4 md:grid-cols-2">
        <div>
          <h3 className="font-medium">Entity matching (held-out hybrid)</h3>
          <pre className="mt-2 max-h-64 overflow-auto rounded bg-[var(--background)] p-2 text-xs">
            {matching ? JSON.stringify(matching, null, 2) : "—"}
          </pre>
        </div>
        <div>
          <h3 className="font-medium">Reconciliation (held-out)</h3>
          <pre className="mt-2 max-h-64 overflow-auto rounded bg-[var(--background)] p-2 text-xs">
            {recon ? JSON.stringify(recon, null, 2) : "—"}
          </pre>
        </div>
      </div>
      <div className="prism-card p-4 text-sm">
        <h3 className="font-medium">Artifact availability</h3>
        <ul className="mt-2 list-inside list-disc text-[var(--muted)]">
          {lab
            ? Object.entries(lab.artifacts_available).map(([k, ok]) => (
                <li key={k}>
                  {k}: {ok ? "present" : "missing"}
                </li>
              ))
            : null}
        </ul>
      </div>
        </>
      )}
      {!showcase ? (
        <p className="text-xs text-[var(--muted)]">
          Phase 5 frozen: {lab?.frozen_config ? "loaded" : "missing"} (PRISM_EVAL_HELD_OUT=1). Phase 5B:{" "}
          {(lab as { frozen_config_phase5b?: unknown })?.frozen_config_phase5b ? "loaded" : "missing"}{" "}
          (PRISM_EVAL_SEALED=1).
        </p>
      ) : null}
    </div>
  );
}