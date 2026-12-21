# PRISM technical benchmark report (verified)

**Phase:** 5D frozen · **Purpose:** Engineering evidence for portfolio (synthetic cohorts only)

This report cites committed artifacts under `experiments/output/`. Values are copied from those files — not estimates.

---

## 1. Extraction (sealed independent cohort)

| Metric | Cohort | n | Value | Artifact |
|--------|--------|---|-------|----------|
| Digital PDF critical F1 | phase5d_final | 40 | **0.952** | `phase5d_sealed_evaluation.json` → `by_format.digital_pdf` |
| Synthetic scan critical F1 | phase5d_final | 40 | **0.575** | same → `by_format.synthetic_scan_png` |
| Aggregate critical F1 | phase5d_final | 80 | **0.765** | `aggregate.critical_field_f1` |
| Classification accuracy | phase5d_final | 80 | **0.925** | `classification.rate` |
| Mean latency (digital) | phase5d_final | 40 | **~6.7 ms** | `by_format.digital_pdf.mean_latency_ms` |
| Mean latency (scan) | phase5d_final | 40 | **~3590 ms** | `by_format.synthetic_scan_png.mean_latency_ms` |

**Historical reference (preserved):** Phase 5C sealed n=120, aggregate critical F1 **0.856** (`phase5c_sealed_evaluation.json`).

**Limitation:** Cohorts are programmatically generated PDF/PNG — not customer mailrooms or camera scans.

---

## 2. Automated approval readiness

| Metric | Cohort | n | Value | Artifact |
|--------|--------|---|-------|----------|
| Incorrect automatic readiness | dev+calibration | 297 | **0** | `phase5d_readiness_evaluation.json` |
| Automation (all documents) | dev+calibration | 297 | **70.4%** | `automation_coverage_all` |
| Automation (eligible invoices) | dev+calibration | 97 eligible | **66.0%** | `automation_coverage_eligible` |
| Unnecessary manual review | dev+calibration | 297 | 59 (19.9%) | `buckets` |

**Eligible definition:** predicted invoice + production `HybridMatcher` supplier **auto_matched** (no ground-truth oracle).

**Denominator note:** The **66.0%** eligible-automation rate uses **97** operationally eligible invoices only (`automation_coverage_eligible` ÷ `operationally_eligible_invoices`). The **70.4%** “all documents” rate uses **n=297** dev+calibration documents (`automation_coverage_all`). Do not mix these denominators.

---

## 3. ERP integration reliability

| Test | Result | Artifact |
|------|--------|----------|
| Fresh PO → upload → approve → authorize → draft bill | **1** new draft bill | `phase4b_fresh_integration.json` |
| Unauthorized write before authorization | **blocked** | `erp_write_before_authorize: false` |
| Async extraction | Celery succeeded | `async_processing` |

---

## 4. Security & regression

| Check | Result |
|-------|--------|
| API + workers + intelligence pytest | **40/40** pass (Phase 6 sign-off run) |
| Tenant-scoped document APIs | Enforced in API tests |
| Duplicate ingestion | Fingerprint gate (see overview metrics) |

---

## 5. Explicit non-claims

- These metrics do **not** represent production customer SLAs.
- Scanned-document automation is **not** supported without human review (`scan_default_review_required` policy).
- Line-row completeness on synthetic scans remains low; do not infer line-level ERP auto-posting from header F1 alone.

**Reproduce:** commands in `PRISM_STATUS.md` and `README.md`.