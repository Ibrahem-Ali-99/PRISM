"use client";

import { useEffect, useState } from "react";
import { clientBasePath, isShowcaseClient } from "@/showcase/config";

export type Rate = { numerator: number; denominator: number; rate: number | null; wilson_95ci: [number, number] | null };

export type Cohort = {
  label: string;
  documents: number;
  digital_pdf: { critical_fields: { f1: number }; line_cells: { f1: number } };
  automation_valid_digital: Rate;
  incorrect_automatic_readiness: Rate;
  reconciliation_critical_false_pass: Rate;
};

export type Summary = {
  data: string;
  release_status: string;
  known_defect: { summary: string };
  corrected_claims: { claim: string; published: string; published_code: string; release_code: string }[];
  independent_frozen: Cohort[];
  post_fix_regression: { note: string; cohorts: Cohort[] };
  optimization_cohort: { note: string };
};

export const percent = (value: number) => `${(value * 100).toFixed(1)}%`;

export function useValidationSummary() {
  const [summary, setSummary] = useState<Summary | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    // Only the recorded demo is served under a base path; elsewhere the first path segment is a route.
    fetch(`${isShowcaseClient() ? clientBasePath() : ""}/benchmarks/phase9_validation.json`)
      .then(async (res) => {
        if (!res.ok) throw new Error(String(res.status));
        setSummary((await res.json()) as Summary);
      })
      .catch(() => setFailed(true));
  }, []);

  return { summary, failed };
}
