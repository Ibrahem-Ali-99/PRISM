/**
 * The two 500-invoice runs, copied from docs/evidence/validation/e2e_500 and e2e_500_after_fix.
 * Change a figure here only together with the evidence it comes from.
 */
export const BENCHMARK_HEADLINES = [
  { figure: "3,992 / 4,000", label: "key fields read correctly" },
  { figure: "100 / 100", label: "planted errors caught, 0 wrongly cleared" },
  { figure: "399 / 400", label: "valid invoices became exact Odoo bills" },
  { figure: "399 / 399", label: "bills matched to the cent" },
  { figure: "USD 7.34M", label: "total value of those bills" },
  { figure: "1.2 s", label: "median, upload to draft bill" },
];

/** Measure, first run, second run. */
export const BENCHMARK_RUNS: [string, string, string][] = [
  ["Key fields read correctly", "4000 / 4000", "3992 / 4000 (one invoice never processed)"],
  ["Line item cells read correctly", "10060 / 10112", "9876 / 9900 (the 24 missing are that invoice)"],
  ["Invoices with every field and line correct", "450 / 500", "499 / 500"],
  ["Planted errors caught, all five types", "100 / 100", "100 / 100"],
  ["of which on a correctly read document", "89", "100"],
  ["Wrong prices a reviewer could still submit", "18 / 20", "20 / 20"],
  ["Invalid invoices wrongly cleared", "0 / 100", "0 / 100"],
  ["Valid invoices cleared with no correction", "361 / 400", "399 / 400"],
  ["Cleared invoices refused at the Odoo write", "118 / 361", "0 / 399"],
  ["Draft bills matching to the cent", "243 / 243", "399 / 399"],
  ["Total value of those bills (different data)", "USD 4,085,863.68", "USD 7,335,915.79"],
  ["Valid invoices that ended as a correct bill, untouched", "243 / 400", "399 / 400"],
  ["Upload to result, median / p95", "0.163 s / 0.181 s (n=500)", "0.105 s / 0.176 s (n=499)"],
  ["Upload to draft bill, median / p95", "1.23 s / 1.43 s", "1.16 s / 1.36 s"],
];

/** Results from before the 500-invoice runs, with what each one does not show. */
export const EARLIER_RESULTS = [
  { figure: "195 of 297", tag: "Regression figure", claim: "documents needed no correction on the templates PRISM was built for.", limit: "Synthetic documents used during development, so a regression figure." },
  { figure: "0 of 195", tag: "Not independent", claim: "of those were automated with a wrong value, line items included.", limit: "Re-measured after the fixes, so not independent evidence." },
  { figure: "26 of 26", tag: "Structured inputs", claim: "held-out reconciliation cases were decided correctly.", limit: "Structured inputs, not extracted documents." },
  { figure: "35 of 70", tag: "Previous code", claim: "ready invoices from new suppliers were wrong in an independent test of the previous code.", limit: "Fixed in this release, and confirmed only on data already seen." },
  { figure: "0 of 216", tag: "Unseen layouts", claim: "documents on unseen layouts were automated. All went to manual review.", limit: "Extraction does not generalize to new layouts." },
];
