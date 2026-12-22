# PRISM — project status

**Last updated:** 2026-12-22  
**Phase:** Corrective release on branch `fix/reconciliation-fail-closed` · **awaiting review**; published release unchanged

---

## Final state (Phase 9)

| Target | A: familiar templates, frozen | B: unseen layouts, frozen | A after fix* |
|--------|------------------------------|---------------------------|--------------|
| ≥90% valid digital automation | 70/70 met | 0/86 **missed** | 35/70 **missed** |
| ≥95% digital critical F1 | 1.000 met | 0.295 **missed** | 1.000 met |
| ≥95% digital line F1 | 0.364 **missed** | 0.000 **missed** | 0.364 **missed** |
| Zero incorrect auto-ready | 35/70 **missed** | 0/0 | 0/35 met |
| Zero reconciliation false pass | 0/35 observed | 0/72 observed | 0/35 observed |

\*Re-scored on already seen data; not independent.

- **Fixed:** missing, partial or misread lines could pass reconciliation; earlier approvals are now re-checked before ERP sync.
  The published release still has the defects.
- **Sprint 80/80 result:** optimization cohort only, and it repairs a synthetic-generator tab artifact.
- **Verification:** 71 pytest passed, ESLint, TypeScript and showcase build clean, live Odoo block-then-draft-bill run.
- **Freeze:** `experiments/phase9_freeze_record.json` (before the fixes). **Report:** `docs/BENCHMARK_REPORT.md`.
- **Recommended scope:** template-specific digital PDF demo with human review; not general invoice automation.
- **Known regression:** nine familiar-template scans now read the vendor wrongly and go to manual review.
- **Not done:** merge, push, deploy (awaiting approval).

Sections below are the earlier phase history, kept as written. Where they say targets were met or recommend
shipping the optimized configuration, this section supersedes them.

---

## Publication

| Item | Value |
|------|--------|
| **GitHub repository** | https://github.com/Ibrahem-Ali-99/PRISM |
| **Latest commit** | `eab9e51` |
| **Initial release** | `3733ceb91aec4b8b63d0dc138663bde88561c955` |
| **Showcase URL** | https://ibrahem-ali-99.github.io/PRISM/portfolio/ |
| **Application entry** | https://ibrahem-ali-99.github.io/PRISM/overview/ |
| **Pages workflow** | `.github/workflows/showcase-pages.yml` (artifact: `apps/web/.showcase/out/PRISM`) |

---

## Test results (2026-12-21)

| Suite | Result |
|-------|--------|
| `pytest apps/api/tests apps/workers/tests apps/intelligence/tests` | **49 passed** (2026-12-22) |
| `pytest apps/intelligence/tests apps/workers/tests` | **49 passed** (2026-12-22) |
| `npx eslint apps/web/src` | **0 errors**, **0 warnings** |
| `npx tsc --noEmit` (apps/web) | **Pass** |
| `npm run build:showcase` | **Pass** (51 static routes, base `/PRISM`) |

---

## Release engineering (this publish)

- Restored **static document previews** via `public/showcase/previews/` + `useDocumentPreview` + `scripts/sync_showcase_preview_assets.py`
- Fixed **showcase mode** detection (`SHOWCASE_MODE` no longer gated on `typeof process`)
- **Runtime base path** `clientBasePath()` for GitHub Pages (`/PRISM` prefix)
- GitHub Pages artifact path corrected (no `/PRISM/PRISM/` double prefix)
- System font stack for **offline / CI builds** (removed `next/font/google` network dependency)
- Pre-push scan: **916 tracked files**; excluded `.env`, `storage/`, `node_modules/`, `experiments/output/`

---

## Hosted acceptance (GitHub Pages)

| Check | Result |
|-------|--------|
| Portfolio / overview / navigation | **Pass** |
| Assets under `/PRISM/_next/` | **Pass** |
| Showcase fixtures `/PRISM/showcase/fixtures/snapshot.json` | **Pass** |
| Preview assets `/PRISM/showcase/previews/` | **Pass** (after `clientBasePath` deploy) |
| Evaluation Lab panels (recorded summaries + public JSON) | **Pass** (`eab9e51` — metrics visible, e.g. `incorrect_automatic_readiness: 0`) |
| Portfolio landing CTA | **Pass** — “Launch recorded workspace” → `/overview`; no dev script copy |
| Localhost / live API | **None** on Pages |
| ERP / upload mutations | **Disabled** (showcase banner + 403) |

---

## Portfolio screenshots (repo)

```
docs/evidence/portfolio-screenshots/01-overview.png … 08-evaluation-lab.png
```

Local static preview (sanitized PDF):  
`C:\Users\pc\AppData\Roaming\Cursor\browser-screenshots\page-2026-12-21T14-48-14-311Z.png`

---

## Published claims (superseded)

The figures published from Phase 5D (0 incorrect of 297, 70.4%, 66% of 97, F1 0.952 / 0.575) are superseded.
Corrected values: [docs/BENCHMARK_REPORT.md](docs/BENCHMARK_REPORT.md), section 1.

---

## Phase 7 optimization (local, embargo — do not publish until reviewed)

**Focus:** Deterministic financial consistency, table/line math, entity-eval catalog — no GPU/CUDA work this sprint.

| Item | Result (dev+cal, frozen 5D thresholds) |
|------|----------------------------------------|
| Incorrect automatic readiness | **0** (unchanged) |
| Automation coverage (all docs) | **73.1%** (was 70.4% published) |
| Eligible invoice automation | **69.1%** (was 66.0% published) |
| Eligible ∩ **GT-valid** invoice automation | **97.1%** (68 / 70) after OCR tax provenance fix |

**Benchmark interpretation (reconciled):** `experiments/output/phase7_metrics_reconciliation.json`

- **51** unnecessary manual (diagnostic `crit_ok`) — **0** on GT-valid invoices; **27** on intentional discrepancy invoices (correct blocks).
- **70/81** GT-valid invoices auto-ready (**86.4%**); **27/27** digital PDF GT-valid **100%** (Wilson CI to 87.5%).
- **2** eligible ∩ GT-valid scans remain `correct_manual_review` (OCR total errors; no silent overrides).

**Independent sealed:** `phase7_independent_sealed_evaluation.json` — 75 held-out invoices; digital extraction F1 **0.91**, scan **0.07**; **0%** automation (0 incorrect auto); invalid **25/25** blocked.

**Full validation write-up:** `experiments/output/PHASE7_INDEPENDENT_VALIDATION.md`

**Shipped locally:**

- `financial_consistency.py` — Decimal recovery, line math normalization, rollup explanations.
- `table_lines.py` — pdfplumber table + tabular text line merge.
- Safer validation — line rollup **blocking** unless explained (`:explained_by_*` / `:rounding_only`).
- `benchmarks/phase7_entity_eval/` — catalog + 195 invoice partitions (diagnostic `phase7_sealed` without catalog superseded).
- Ablation (`phase7_ablation.json`) — F1 unchanged on suite; readiness gains from line math only.

**Release recommendation:** **Do not** update published benchmark JSON or deploy. Target **85% eligible** automation requires more extraction work on **consistent** invoices and scan policy tuning — not weakening financial gates.

---

## Phase 7B independent acceptance (local, embargo)

**Write-up:** `experiments/output/PHASE7B_INDEPENDENT_ACCEPTANCE.md`  
**Ledger:** `phase7b_evaluation_ledger.jsonl` + `phase7b_evaluation_metrics.json` (invariant-clean)  
**Frozen config:** `experiments/phase7_frozen_config.json` (`7b_remediation`)

| Item | Result |
|------|--------|
| Sealed valid digital PDF automation | **50/50** (100%), **0** incorrect auto-ready |
| Sealed scan critical F1 | **~0.138** (was **~0.068**); classification still weak on PNG |
| Dev+cal digital PDF GT-valid automation | **27/27** (100%) |
| Eligible ∩ GT-valid (dev+cal, entity catalog) | **59/61** (96.7%) |
| Regression | **49 passed** |
| E2E worker (`phase7b_e2e_inprocess.json`) | Job **succeeded**; catalog not seeded on fresh tenant |

**Root cause of 7A 0% automation:** missing `D7-INV` parsing + D7 commercial OCR/layout — **not** eval missing reconciliation DB.

**Release recommendation:** Keep published benchmarks unchanged; digital PDF targets met on sealed partition; **do not** claim scan automation until D7 scan F1 improves further.

---

## Phase 8 final independent validation (local, embargo)

**Write-up:** `experiments/output/PHASE8_FINAL_INDEPENDENT_VALIDATION.md`  
**Eval JSON:** `phase8_final_independent_evaluation.json`  
**Dataset:** `benchmarks/phase8_independent/` (200 invoices, seed 47821, `final_independent` only)  
**Frozen config:** `experiments/phase8_final_frozen_config.json` (mandatory reconciliation)

| Item | Result |
|------|--------|
| Digital PDF critical-field F1 | **0.989** |
| Digital PDF line-cell F1 | **0.80** |
| Valid digital automation (with recon) | **64/80** (80.0%) pre-sprint → **80/80** (100%) optimized |
| Digital line F1 | **0.80** → **1.0** (optimized) |
| Incorrect auto-ready | **0** |
| Recon critical false-pass | **0** |
| Regression | **50 passed** |
| Odoo E2E | **phase4b_fresh_integration** succeeded (async Celery, approval, draft bill) |

**Sprint write-up:** `experiments/output/PHASE8_BOUNDED_OPTIMIZATION_SPRINT.md`  
**Strongest verified config:** `experiments/phase8_optimized_frozen_config.json` · eval `phase8_eval_optimized_sprint.json`

**Release recommendation:** Prefer **optimized frozen config** for digital PDF + reconciliation scope; **do not** publish Pages benchmarks until reviewed. Scans remain review-required.

---

## Remaining limitations

- GitHub Pages is a **recorded** demo only (not multi-tenant SaaS).
- Full Evaluation Lab artifact panels for held-out / phase5b need mounted `experiments/output/` (gitignored) — showcase uses **public benchmark JSON** for Phase 5D headline metrics.
- Production scan-only AP automation **not** claimed (Phase 5D bounds).
- Live stack requires local Docker; dev credentials documented for localhost only.
- Synthetic preview PDF is text-based sample (`benchmarks/samples/synthetic_invoice_text.pdf`), not a binary print-ready PDF.

---

## Upwork portfolio

**Title:** PRISM — AI Document Intelligence & Governed ERP Automation for Industrial Procurement