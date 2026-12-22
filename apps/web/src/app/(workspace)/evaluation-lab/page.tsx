"use client";

import { useEffect, useState } from "react";
import { PageHeader } from "@/components/PageHeader";
import { ValidationSummary } from "@/components/ValidationSummary";
import { api } from "@/lib/api";
import { clientBasePath, isShowcaseClient } from "@/showcase/config";

async function fetchPublicBenchmark(path: string): Promise<Record<string, unknown> | null> {
  try {
    const res = await fetch(`${clientBasePath()}${path}`);
    if (res.ok) return (await res.json()) as Record<string, unknown>;
  } catch {
    /* ignore */
  }
  return null;
}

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
  const [ready5d, setReady5d] = useState<Record<string, unknown> | null>(null);
  const [sealed5d, setSealed5d] = useState<Record<string, unknown> | null>(null);
  const [message, setMessage] = useState("");

  useEffect(() => {
    async function resolvePhase5d(
      key: "phase5d_readiness" | "phase5d_sealed",
      publicFile: string,
      summaries: Record<string, unknown>,
      available: boolean,
    ) {
      return (
        (await fetchPublicBenchmark(publicFile)) ??
        (available ? await tryBenchmarkArtifact(key) : null) ??
        summaryRecord(summaries, key)
      );
    }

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
        setReady5d(
          await resolvePhase5d(
            "phase5d_readiness",
            "/benchmarks/phase5d_readiness.json",
            summaries,
            Boolean(avail.phase5d_readiness),
          ),
        );
        setSealed5d(
          await resolvePhase5d(
            "phase5d_sealed",
            "/benchmarks/phase5d_sealed.json",
            summaries,
            Boolean(avail.phase5d_sealed),
          ),
        );
      })
      .catch(async () => {
        if (!showcase) {
          setMessage("Run Phase 5 benchmark scripts and ensure API can read experiments/output.");
          return;
        }
        setReady5d(await fetchPublicBenchmark("/benchmarks/phase5d_readiness.json"));
        setSealed5d(await fetchPublicBenchmark("/benchmarks/phase5d_sealed.json"));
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
            ? "Recorded synthetic benchmark summaries — no live API or experiments mount."
            : "Frozen cohort results from experiments/output."
        }
      />
      {message ? <p className="text-sm text-amber-800">{message}</p> : null}
      <ValidationSummary />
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
        <h3 className="font-medium">Superseded: Phase 5D readiness (header fields only)</h3>
        {ready5d ? (
          <pre className="mt-2 max-h-72 overflow-auto rounded bg-[var(--surface-muted)] p-2 text-xs">
            {JSON.stringify(ready5d, null, 2)}
          </pre>
        ) : (
          <p className="text-[color:var(--text-muted)]">Phase 5D readiness summary not available.</p>
        )}
      </div>
      <div className="prism-card p-4 text-sm">
        <h3 className="font-medium">Superseded: Phase 5D sealed extraction</h3>
        {sealed5d ? (
          <pre className="mt-2 max-h-72 overflow-auto rounded bg-[var(--surface-muted)] p-2 text-xs">
            {JSON.stringify(sealed5d, null, 2)}
          </pre>
        ) : (
          <p className="text-[color:var(--text-muted)]">Phase 5D sealed evaluation summary not available.</p>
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