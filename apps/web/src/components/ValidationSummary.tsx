"use client";

import { useEffect, useState } from "react";
import { clientBasePath } from "@/showcase/config";

type Rate = { numerator: number; denominator: number; rate: number | null; wilson_95ci: [number, number] | null };

type Cohort = {
  label: string;
  documents: number;
  digital_pdf: { critical_fields: { f1: number }; line_cells: { f1: number } };
  automation_valid_digital: Rate;
  incorrect_automatic_readiness: Rate;
  reconciliation_critical_false_pass: Rate;
};

type Summary = {
  data: string;
  release_status: string;
  known_defect: { summary: string };
  corrected_claims: { claim: string; published: string; published_code: string; release_code: string }[];
  independent_frozen: Cohort[];
  post_fix_regression: { note: string; cohorts: Cohort[] };
  optimization_cohort: { note: string };
};

const percent = (value: number) => `${(value * 100).toFixed(1)}%`;

function formatRate(rate: Rate): string {
  if (rate.rate === null) return `none auto-ready (0/0)`;
  const interval = rate.wilson_95ci ? `, 95% CI ${percent(rate.wilson_95ci[0])}–${percent(rate.wilson_95ci[1])}` : "";
  return `${percent(rate.rate)} (${rate.numerator}/${rate.denominator}${interval})`;
}

export function ValidationSummary() {
  const [summary, setSummary] = useState<Summary | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    fetch(`${clientBasePath()}/benchmarks/phase9_validation.json`)
      .then(async (res) => {
        if (!res.ok) throw new Error(String(res.status));
        setSummary((await res.json()) as Summary);
      })
      .catch(() => setFailed(true));
  }, []);

  if (failed) return <p className="text-[13px] text-[color:var(--danger)]">Validation summary unavailable.</p>;
  if (!summary) return null;

  return (
    <section className="prism-card p-4 text-[13px] space-y-3">
      <h3 className="font-medium">Validation results (synthetic data)</h3>
      <p className="text-[color:var(--danger)]">{summary.release_status}</p>
      <p className="font-medium">Unseen data, frozen code (independent)</p>
      <div className="overflow-x-auto">
        <table className="w-full text-left">
          <thead className="text-[color:var(--text-muted)]">
            <tr>
              <th className="py-1 pr-4 font-medium">Cohort</th>
              <th className="py-1 pr-4 font-medium">Digital field F1</th>
              <th className="py-1 pr-4 font-medium">Digital line F1</th>
              <th className="py-1 pr-4 font-medium">Valid digital automated</th>
              <th className="py-1 pr-4 font-medium">Incorrect auto-ready</th>
              <th className="py-1 font-medium">Reconciliation false pass</th>
            </tr>
          </thead>
          <tbody>
            {summary.independent_frozen.map((cohort) => (
              <tr key={cohort.label} className="border-t" style={{ borderColor: "var(--border)" }}>
                <td className="py-1 pr-4">
                  {cohort.label} (n={cohort.documents})
                </td>
                <td className="py-1 pr-4">{percent(cohort.digital_pdf.critical_fields.f1)}</td>
                <td className="py-1 pr-4">{percent(cohort.digital_pdf.line_cells.f1)}</td>
                <td className="py-1 pr-4">{formatRate(cohort.automation_valid_digital)}</td>
                <td className="py-1 pr-4">{formatRate(cohort.incorrect_automatic_readiness)}</td>
                <td className="py-1">{formatRate(cohort.reconciliation_critical_false_pass)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p>
        <strong>Defect:</strong> {summary.known_defect.summary}
      </p>
      <div>
        <p className="font-medium">After the fix</p>
        <p className="text-[color:var(--text-muted)]">{summary.post_fix_regression.note}</p>
        <ul className="mt-1 list-disc list-inside">
          {summary.post_fix_regression.cohorts.map((cohort) => (
            <li key={cohort.label}>
              {cohort.label}: valid digital automated {formatRate(cohort.automation_valid_digital)}; incorrect auto-ready{" "}
              {formatRate(cohort.incorrect_automatic_readiness)}
            </li>
          ))}
        </ul>
      </div>
      <div>
        <p className="font-medium">Familiar templates: published claims, corrected</p>
        <div className="overflow-x-auto">
          <table className="mt-1 w-full text-left">
            <thead className="text-[color:var(--text-muted)]">
              <tr>
                <th className="py-1 pr-4 font-medium">Claim</th>
                <th className="py-1 pr-4 font-medium">Published (superseded)</th>
                <th className="py-1 pr-4 font-medium">Previous release, re-measured</th>
                <th className="py-1 font-medium">Corrective release</th>
              </tr>
            </thead>
            <tbody>
              {summary.corrected_claims.map((row) => (
                <tr key={row.claim} className="border-t" style={{ borderColor: "var(--border)" }}>
                  <td className="py-1 pr-4">{row.claim}</td>
                  <td className="py-1 pr-4">{row.published}</td>
                  <td className="py-1 pr-4">{row.published_code}</td>
                  <td className="py-1">{row.release_code}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
      <p className="text-[color:var(--text-muted)]">
        {summary.data} Scanned documents require review. Optimization-cohort results are excluded from this table:{" "}
        {summary.optimization_cohort.note}
      </p>
    </section>
  );
}
