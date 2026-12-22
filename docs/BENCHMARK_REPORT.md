# PRISM benchmark report

All data is **synthetic**. None of these figures describes customer production performance.

**Release status: not ready as general invoice automation.** Extraction does not generalize to unseen layouts.
The corrective release fixes reconciliation defects present in the previous release (`bf87c01`).

Two kinds of result are reported and must not be mixed:

- **Familiar templates** (section 1): layouts the extractors were developed against. These are regression figures.
- **Unseen data** (section 3): generated after the code was frozen. Only cohort B uses unseen layouts.

Evidence files are in [evidence/validation](evidence/validation).

## 1. Familiar templates: published claims, corrected

Same harness and cohorts, run on the published code (`bf87c01`) and on the corrective release.

| Claim | Published (superseded) | Published code, re-measured | Corrective release |
|-------|------------------------|-----------------------------|--------------------|
| Automation, all documents | 70.4% of 297 | 209/297 (70.4%) | **195/297 (65.7%, CI 60.1–70.8%)** |
| Automation, eligible invoices | 66.0% of 97 | 64/97 (66.0%) | **56/88 (63.6%, CI 53.2–72.9%)** |
| Incorrect auto-ready, header fields only | 0 | 0 | 0 |
| Incorrect auto-ready, including line items | not measured | **1/209** | **0/195** (CI 0–1.9%) |
| Digital PDF critical-field F1 (n=40) | 0.952 | 0.952 | 0.952 |
| Digital PDF line-item F1 (n=40) | not published | **0.000** | 1.000 (regression figure, see below) |
| Scan critical-field / line-item F1 (n=40) | 0.575 / not published | 0.601 / 0.106 | 0.611 / 0.175 |
| Reconciliation engine, held-out structured cases | 26/26 | 26/26 | 26/26 |

- The published 0.952 described header fields. On the same 40 digital PDFs the published code extracted no correct
  line cell. Line extraction was improved after this cohort had been seen, so 1.000 is not independent.
- The eligible denominator fell from 97 to 88: the newer OCR path reads the vendor on nine scans as
  `Acme Supplier: LLC`, which no longer matches the catalog. They go to manual review. Not fixed in this release.
- Scan F1 re-measured here differs from the published 0.575; OCR output depends on the installed Tesseract.
- The reconciliation cases are hand-structured inputs; none has an empty line list, so they could not find the defect.

## 2. Defects fixed by the corrective release

All were present in the previous release.

1. An invoice with no extracted lines returned `passed` if its header added up (99,999.00 against a 125.00 order).
2. The extractor and review editor write `qty`; the API read `quantity`, so lines reconciled with quantity 0.
3. A missing subtotal was derived from the extracted lines, so partial lines were checked against themselves.
4. A printed unit price was rewritten to fit the line total, hiding a misread quantity.
5. A grand total that did not equal subtotal + tax + freight was only an approvable warning.
6. A unit price that differed from the purchase order still counted as ready without correction.

Reconciliation now blocks each of these, and ERP sync re-checks the stored invoice so earlier approvals cannot
write a bill. Tests: `test_reconciliation_missing_lines.py`, `test_reconciliation_fail_closed.py`,
`test_erp_sync_line_integrity.py`, `test_price_gap_readiness.py`.

What these checks cannot catch: misreadings that stay arithmetically consistent, or an error smaller than the
rounding tolerance. A unit price that differs from the purchase order stays a warning that a person may approve; it is never
"ready without correction".
There is no control to add a line in the review screen, so an invoice with no lines stays blocked there.

## 3. Unseen data (2026-12-22, frozen code, one pass each, before the fix)

Code and configuration were hashed before the cohorts were generated (`experiments/phase9_freeze_record.json`).
Mandatory three-way reconciliation was on. Metrics come from one per-document ledger per cohort
(`evidence/validation/<cohort>_ledger.jsonl`).

- **A** (`phase9_fresh`, n=210): new supplier identities, but the same three text templates as the optimization cohort.
- **B** (`phase9_diverse`, n=216): 24 families with new identifier, SKU, label, date and table conventions.
  Written after the freeze by someone who had read the parsers; it was not adjusted after scoring.

| Metric | A | B |
|--------|---|---|
| Digital critical fields P / R / F1 | 1.000 / 1.000 / 1.000 | 0.534 / 0.204 / 0.295 |
| Digital line-cell F1 | 0.364 | 0.000 |
| Scan critical-field F1 / line F1 | 0.592 / 0.351 | 0.313 / 0.000 |
| Valid digital invoices automated | 70/70 (95% CI 94.8–100%) | 0/86 (0–4.3%) |
| All invoices automated | 70/210 (33.3%, CI 27.3–40.0%) | 0/216 (0–1.8%) |
| Manual review | 140/210 (66.7%) | 216/216 (100%) |
| **Incorrect automatic readiness** | **35/70 (50%, CI 38.6–61.4%)** | 0/0 (nothing automated) |
| Invalid invoices held | 35/35 (CI 90.1–100%) | 72/72 (CI 94.9–100%) |
| Reconciliation critical false pass | 0/35 | 0/72 |
| Mean latency, digital / scan | 13 ms / 2594 ms | 19 ms / 4983 ms |

Latency covers in-process extraction, matching and reconciliation; it excludes queue, database and ERP.

**Incorrect automatic readiness** here is strict: auto-ready while the transaction is invalid, or any critical
field or line cell is wrong. All 35 cases in A are invoices with correct headers and **no extracted lines**.
Holding auto-ready documents that have no lines would, counted from the ledger and not re-run, remove all 35 and
leave valid digital automation at 35/70.

The zero false-pass counts do not show reconciliation is safe: the invalid invoices in these cohorts were stopped
by other checks, and none combined a lines-only defect with empty extraction.

### Corrective release on the same cohorts

Already seen, so this is a **regression check, not independent evidence**.

| | Valid digital automated | Incorrect auto-ready | Invalid held | Critical false pass |
|--|-------------------------|----------------------|--------------|---------------------|
| A (familiar templates) | 35/70 (was 70/70) | 0/35 (was 35/70) | 35/35 | 0/35 |
| B (unseen layouts) | 0/86 | 0/0 | 72/72 | 0/72 |
| Optimization cohort | 80/80 | 0/80 | 40/40 | 0/40 |

A's loss is the invoices that had been passing with no lines.

## 4. Optimization cohort (not independent)

`phase8_independent`, 200 invoices, used to develop the sprint change.

| | Before | After |
|--|--------|-------|
| Valid digital automation | 64/80 | 80/80 |
| Digital critical-field F1 | 0.989 | 1.000 |
| Digital line F1 | 0.800 | 1.000 |

The change repairs `n` characters where the generator drew tab characters: ReportLab renders `\t` as a
ZapfDingbats box that extracts as `n`. The row repair matches only `P8-` SKUs. It is not evidence of better
extraction on real documents.

## 5. Verification (2026-12-22)

| Check | Result |
|-------|--------|
| API, worker and intelligence pytest | 77 passed |
| ESLint, TypeScript, showcase build | passed |
| Live Odoo run, corrective release (`e2e_release.json`) | no lines extracted: blocked; partial lines: blocked; quantity above receipt: blocked; correct lines: passed, 1 draft bill |
| ERP write before authorization | blocked |
| Re-upload of the same file; replay of the sync operation | deduplicated; no second bill |

The earlier `phase4b_fresh_integration.json` replaces extracted fields with fixed values before reconciliation,
so it verifies approval and ERP sync only. The worker image has no Tesseract: the containerised stack cannot OCR
scanned documents. Scan figures above come from the host environment.

## 6. Reproduce

The freeze record describes the code **before** the fixes, so `experiments/phase9_freeze.py --check` now reports the
changed files. Re-scoring:

```powershell
$env:PYTHONPATH="apps/api/src;apps/intelligence/src;apps/workers/src"
.\.venv\Scripts\python.exe experiments\run_phase9_fresh_eval.py phase9_fresh --post-fix=mylabel
.\.venv\Scripts\python.exe experiments\remeasure_published_claims.py release out.json
```

The evaluation script refuses to overwrite an existing result.
