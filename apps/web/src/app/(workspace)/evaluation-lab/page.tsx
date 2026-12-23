"use client";

import { useEffect, useState } from "react";
import { CircleAlert, ShieldAlert } from "lucide-react";
import { BenchmarkRuns } from "@/components/evaluation/BenchmarkRuns";
import { EARLIER_RESULTS } from "@/components/evaluation/benchmark";
import { CohortComparison } from "@/components/evaluation/CohortComparison";
import { useValidationSummary } from "@/components/evaluation/summary";
import { EmptyNote } from "@/components/prism/Panel";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Heading } from "@/components/workspace/layout";
import { Block, Notice } from "@/components/workspace/parts";
import { api } from "@/lib/api";
import { humanize } from "@/lib/present";
import { isShowcaseClient } from "@/showcase/config";

const ARTIFACTS = ["phase5_held_out", "phase5b_sealed"];

/** Frozen artefacts served by a live API. The recorded demo has none. */
function Artifacts() {
  const [lab, setLab] = useState<Awaited<ReturnType<typeof api.benchmarkLab>> | null>(null);
  const [bodies, setBodies] = useState<Record<string, unknown>>({});
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    api
      .benchmarkLab()
      .then(async (result) => {
        setLab(result);
        const loaded = await Promise.all(
          ARTIFACTS.map(async (key) => {
            const known = result.summaries?.[key];
            const body = known ?? (result.artifacts_available?.[key] ? await api.benchmarkArtifact(key).catch(() => null) : null);
            return [key, body] as const;
          }),
        );
        setBodies(Object.fromEntries(loaded));
      })
      .catch(() => setFailed(true));
  }, []);

  if (failed) return <Notice tone="warning">Run the benchmark scripts and ensure the API can read experiments/output.</Notice>;
  if (!lab) return <EmptyNote>Loading artefacts…</EmptyNote>;

  const held = bodies.phase5_held_out as Record<string, unknown> | null;
  const sections: [string, unknown][] = [
    ["Manifest verification", held?.manifest_verification],
    ["Entity matching, held-out hybrid", held?.matching],
    ["Reconciliation, held-out", held?.reconciliation],
    ["Phase 5B sealed cohort, diagnostic", bodies.phase5b_sealed],
  ];
  return (
    <div className="space-y-2">
      <p className="text-[12.5px] text-muted-foreground">
        Phase 5 frozen configuration {lab.frozen_config ? "loaded" : "missing"}. Artefacts:{" "}
        {Object.entries(lab.artifacts_available).map(([key, present]) => `${humanize(key)} ${present ? "present" : "missing"}`).join(", ")}.
      </p>
      {sections.map(([title, body]) => (
        <details key={title} className="rounded-lg border bg-card">
          <summary className="cursor-pointer px-4 py-2.5 text-[14px] font-semibold">{title}</summary>
          {body ? (
            <pre className="max-h-80 overflow-auto border-t p-4 font-mono text-[12px]">{JSON.stringify(body, null, 2)}</pre>
          ) : (
            <p className="border-t p-4 text-[13px] text-muted-foreground">Not available.</p>
          )}
        </details>
      ))}
    </div>
  );
}

export default function EvaluationLabPage() {
  const showcase = isShowcaseClient();
  const { summary, failed } = useValidationSummary();

  return (
    <div className="space-y-4">
      <Heading title="Evaluation Lab" description="What PRISM has been measured doing, on which data, and how far each number can be trusted." />
      <Tabs defaultValue="benchmark" className="gap-3">
        <TabsList className="h-auto! max-w-full flex-wrap justify-start *:flex-none">
          <TabsTrigger value="benchmark">500-invoice benchmark</TabsTrigger>
          <TabsTrigger value="earlier">Earlier results</TabsTrigger>
          <TabsTrigger value="independent">Independent results</TabsTrigger>
          <TabsTrigger value="fixed">After the fix</TabsTrigger>
          <TabsTrigger value="claims">Corrected claims</TabsTrigger>
          {showcase ? null : <TabsTrigger value="artifacts">Frozen artefacts</TabsTrigger>}
        </TabsList>
        <TabsContent value="benchmark">
          <BenchmarkRuns />
        </TabsContent>
        <TabsContent value="earlier" className="space-y-3">
          {summary ? (
            <>
      <div className="grid gap-3 @[900px]/main:grid-cols-2">
        <div className="flex gap-3 rounded-lg border border-danger/30 bg-danger-soft p-4">
          <ShieldAlert aria-hidden="true" className="size-5 shrink-0 text-danger" />
          <div>
            <h2 className="text-[14px] font-semibold text-danger">Release status</h2>
            <p className="text-[13.5px]">{summary.release_status}</p>
            <p className="mt-1 text-[12.5px] text-muted-foreground">{summary.data} Scanned documents require review.</p>
          </div>
        </div>
        <div className="flex gap-3 rounded-lg border border-warning/30 bg-warning-soft p-4">
          <CircleAlert aria-hidden="true" className="size-5 shrink-0 text-warning" />
          <div>
            <h2 className="text-[14px] font-semibold text-warning">Defect found and fixed</h2>
            <p className="text-[13px]">{summary.known_defect.summary}</p>
          </div>
        </div>
      </div>
            </>
          ) : null}
          <Block title="Results before the 500-invoice benchmark" note="PRISM is template-specific and needs human review. It is not general invoice automation.">
            <ul className="divide-y">
              {EARLIER_RESULTS.map((row) => (
                <li key={row.figure + row.claim} className="grid gap-2 px-4 py-4 @[760px]/main:grid-cols-[130px_1.3fr_1fr] @[760px]/main:items-center @[760px]/main:gap-6">
                  <span className="text-[22px] font-semibold tabular-nums">{row.figure}</span>
                  <span className="text-[14px]">{row.claim}</span>
                  <span className="text-[13px] text-muted-foreground"><strong className="font-medium text-foreground">{row.tag}.</strong> {row.limit}</span>
                </li>
              ))}
            </ul>
          </Block>
        </TabsContent>
        <TabsContent value="independent">
          <Block title="Unseen data, frozen code" note="Independent evidence. This is the code before the fixes.">
            {summary ? <CohortComparison cohorts={summary.independent_frozen} /> : null}
          </Block>
        </TabsContent>
        {summary ? (
        <TabsContent value="fixed" className="space-y-3">
          <Notice tone="warning">{summary.post_fix_regression.note}</Notice>
          <Block title="Corrective release on the same cohorts" note="Regression check, not independent evidence.">
            <CohortComparison cohorts={summary.post_fix_regression.cohorts} />
          </Block>
        </TabsContent>
        ) : null}
        {summary ? (
        <TabsContent value="claims">
          <Block title="Familiar templates: published claims, corrected" note="The published figure is superseded. Compare the last two columns.">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead className="pl-4">Claim</TableHead>
                  <TableHead>Published, superseded</TableHead>
                  <TableHead>Previous release, re-measured</TableHead>
                  <TableHead className="pr-4">Corrective release</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {summary.corrected_claims.map((row) => (
                  <TableRow key={row.claim}>
                    <TableCell className="pl-4 font-medium whitespace-normal">{row.claim}</TableCell>
                    <TableCell className="whitespace-normal text-muted-foreground">{row.published}</TableCell>
                    <TableCell className="tabular-nums">{row.published_code}</TableCell>
                    <TableCell className={`pr-4 tabular-nums ${row.release_code === row.published_code ? "" : "bg-brand-soft font-semibold"}`}>
                      {row.release_code}
                      {row.release_code === row.published_code ? null : <span className="sr-only"> (changed)</span>}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
            <p className="border-t px-4 py-2 text-[12px] text-muted-foreground">Shaded figures changed in the corrective release.</p>
          </Block>
        </TabsContent>
        ) : null}
        {showcase ? null : <TabsContent value="artifacts"><Artifacts /></TabsContent>}
      </Tabs>
      {failed ? <Notice tone="danger">Earlier results summary unavailable.</Notice> : null}
      {!summary && !failed ? <EmptyNote>Loading earlier results…</EmptyNote> : null}
      {summary ? <p className="text-[12.5px] text-muted-foreground">Optimization-cohort results are not shown on this page: {summary.optimization_cohort.note}</p> : null}
    </div>
  );
}
