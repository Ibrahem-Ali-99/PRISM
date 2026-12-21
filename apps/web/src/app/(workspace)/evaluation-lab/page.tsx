"use client";

import { useEffect, useState } from "react";
import { PageHeader } from "@/components/PageHeader";
import { api } from "@/lib/api";
import { clientBasePath } from "@/showcase/config";

export default function EvaluationLabPage() {
  const [lab, setLab] = useState<Awaited<ReturnType<typeof api.benchmarkLab>> | null>(null);
  const [held, setHeld] = useState<Record<string, unknown> | null>(null);
  const [sealed, setSealed] = useState<Record<string, unknown> | null>(null);
  const [ready5d, setReady5d] = useState<Record<string, unknown> | null>(null);
  const [sealed5d, setSealed5d] = useState<Record<string, unknown> | null>(null);
  const [message, setMessage] = useState("");

  useEffect(() => {
    const loadArtifact = async (
      key: string,
      available: boolean,
      summaries: Record<string, unknown>,
      publicFile: string,
    ): Promise<Record<string, unknown> | null> => {
      if (publicFile) {
        try {
          const res = await fetch(`${clientBasePath()}${publicFile}`);
          if (res.ok) {
            return (await res.json()) as Record<string, unknown>;
          }
        } catch {
          /* fall through */
        }
      }
      if (available) {
        try {
          return await api.benchmarkArtifact(key);
        } catch {
          /* fall through to recorded / public copies */
        }
      }
      const fromSummary = summaries[key];
      if (fromSummary && typeof fromSummary === "object") {
        return fromSummary as Record<string, unknown>;
      }
      try {
        const res = await fetch(`${clientBasePath()}${publicFile}`);
        if (res.ok) {
          return (await res.json()) as Record<string, unknown>;
        }
      } catch {
        /* ignore */
      }
      return null;
    };

    api
      .benchmarkLab()
      .then(async (summary) => {
        setLab(summary);
        const summaries = (summary.summaries ?? {}) as Record<string, unknown>;
        const avail = summary.artifacts_available ?? {};
        if (avail.phase5_held_out) {
          setHeld(await api.benchmarkArtifact("phase5_held_out"));
        }
        if (avail.phase5b_sealed) {
          setSealed(await api.benchmarkArtifact("phase5b_sealed"));
        }
        setReady5d(
          await loadArtifact(
            "phase5d_readiness",
            Boolean(avail.phase5d_readiness),
            summaries,
            "/benchmarks/phase5d_readiness.json",
          ),
        );
        setSealed5d(
          await loadArtifact(
            "phase5d_sealed",
            Boolean(avail.phase5d_sealed),
            summaries,
            "/benchmarks/phase5d_sealed.json",
          ),
        );
      })
      .catch(async () => {
        setMessage("Run Phase 5 benchmark scripts and ensure API can read experiments/output.");
        const pub = async (file: string) => {
          try {
            const res = await fetch(`${clientBasePath()}${file}`);
            if (res.ok) return (await res.json()) as Record<string, unknown>;
          } catch {
            /* ignore */
          }
          return null;
        };
        setReady5d(await pub("/benchmarks/phase5d_readiness.json"));
        setSealed5d(await pub("/benchmarks/phase5d_sealed.json"));
      });
  }, []);

  const mv = held?.manifest_verification as Record<string, Record<string, number>> | undefined;
  const matching = held?.matching as Record<string, Record<string, unknown>> | undefined;
  const recon = held?.reconciliation as Record<string, unknown> | undefined;

  return (
    <div className="space-y-6">
      <PageHeader title="Evaluation Lab" subtitle="Frozen cohort results from experiments/output." />
      {message && <p className="text-sm text-amber-800">{message}</p>}
      <div className="prism-card p-4 text-sm">
        <h3 className="font-medium">Manifest verification</h3>
        {mv ? (
          <pre className="mt-2 overflow-auto rounded bg-[var(--background)] p-2 text-xs">
            {JSON.stringify(mv, null, 2)}
          </pre>
        ) : (
          <p className="text-[var(--muted)]">phase5_held_out_evaluation.json not found.</p>
        )}
      </div>
      <div className="prism-card p-4 text-sm">
        <h3 className="font-medium">Phase 5D readiness (frozen)</h3>
        {ready5d ? (
          <pre className="mt-2 max-h-72 overflow-auto rounded bg-[var(--surface-muted)] p-2 text-xs">
            {JSON.stringify(ready5d, null, 2)}
          </pre>
        ) : (
          <p className="text-[color:var(--text-muted)]">phase5d_readiness_evaluation.json not mounted.</p>
        )}
      </div>
      <div className="prism-card p-4 text-sm">
        <h3 className="font-medium">Phase 5D sealed extraction</h3>
        {sealed5d ? (
          <pre className="mt-2 max-h-72 overflow-auto rounded bg-[var(--surface-muted)] p-2 text-xs">
            {JSON.stringify(sealed5d, null, 2)}
          </pre>
        ) : (
          <p className="text-[color:var(--text-muted)]">phase5d_sealed_evaluation.json not mounted.</p>
        )}
      </div>
      <div className="prism-card p-4 text-sm">
        <h3 className="font-medium">Phase 5B sealed cohort (diagnostic)</h3>
        {sealed ? (
          <pre className="mt-2 max-h-72 overflow-auto rounded bg-[var(--background)] p-2 text-xs">
            {JSON.stringify(sealed, null, 2)}
          </pre>
        ) : (
          <p className="text-[var(--muted)]">Run with PRISM_EVAL_SEALED=1 after freezing phase5b_frozen_config.json.</p>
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
          {lab &&
            Object.entries(lab.artifacts_available).map(([k, ok]) => (
              <li key={k}>
                {k}: {ok ? "present" : "missing"}
              </li>
            ))}
        </ul>
      </div>
      <p className="text-xs text-[var(--muted)]">
        Phase 5 frozen: {lab?.frozen_config ? "loaded" : "missing"} (PRISM_EVAL_HELD_OUT=1). Phase 5B:{" "}
        {(lab as { frozen_config_phase5b?: unknown })?.frozen_config_phase5b ? "loaded" : "missing"} (PRISM_EVAL_SEALED=1).
      </p>
    </div>
  );
}