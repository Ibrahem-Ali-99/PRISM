# PRISM — project status

**Last updated:** 2026-12-21  
**Phase:** **6 — portfolio polish** (complete) → **pre-publication audit** (complete; await publish authorization)

---

## Pre-publication audit summary

| Area | Result |
|------|--------|
| Portfolio screenshots (8 × 1000×750) | **Accepted** — `docs/evidence/portfolio-screenshots/01-overview.png` … `08-evaluation-lab.png` |
| Static showcase build | **Pass** — `apps/web/.showcase/out` (51 routes), base path `/PRISM` |
| Showcase preview (local) | **http://127.0.0.1:4173/PRISM/portfolio/** |
| Pytest (`apps/api/tests` + `apps/intelligence/tests`) | **39 passed** |
| ESLint (`apps/web/src`) | **0 errors**, 2 warnings (existing hooks / review `<img>`) |
| TypeScript (`tsc --noEmit`) | **Pass** |
| `npm run build:showcase` | **Pass** |
| Git repository | **Not initialized** in this workspace — initialize before public push |
| Commit / push / publish | **Not performed** (per instruction) |

### Showcase verification

- Recorded mode only: `NEXT_PUBLIC_SHOWCASE_MODE=1` fixtures; **no localhost API** required after build.
- **Read-only** mutations return `showcase_read_only` (403); ERP sync buttons disabled via recorded responses / banner.
- Direct routes and assets load when served with `npx serve apps/web/.showcase/out` (nested `/PRISM/*` layout from `showcase/build.mjs`).
- **Preview** in showcase is intentionally static (`showcase_preview_static`); live workspace screenshots use real PDF preview.

### Visual audit (live workspace, port 3001)

- Extraction review, reconciliation, exceptions, approvals, integrations: layout and typography consistent with Phase 6 design.
- Demo documents labeled `[SYNTHETIC DEMO]`; evaluation lab shows Phase 5D readiness JSON (297 vs **97 eligible** cohort visible).

### Fixes applied in audit (no scope expansion)

- Screenshot capture: `CAPTURE_BASE_URL`, live API doc id, `h1` wait (`capture-portfolio.mjs`, `scripts/capture_portfolio_screenshots.py`).
- Cross-platform document storage paths (`absolute_document_path` normalizes `\` → `/`).
- Demo invoice PDF bytes for portfolio preview (`seed_phase6_demo.py`).
- Evaluation Lab public fallbacks: `apps/web/public/benchmarks/phase5d_*.json` + summary/artifact cascade.
- GitHub Pages export nesting under `out/PRISM/` in `showcase/build.mjs`.
- Snapshot scrub: Windows absolute paths redacted (`scripts/scrub_showcase_snapshot.py`).

---

## Portfolio screenshot paths

```
docs/evidence/portfolio-screenshots/01-overview.png
docs/evidence/portfolio-screenshots/02-documents.png
docs/evidence/portfolio-screenshots/03-extraction-review.png
docs/evidence/portfolio-screenshots/04-entity-matching.png
docs/evidence/portfolio-screenshots/05-reconciliation.png
docs/evidence/portfolio-screenshots/06-exceptions.png
docs/evidence/portfolio-screenshots/07-integrations.png
docs/evidence/portfolio-screenshots/08-evaluation-lab.png
```

Capture: API `:8000`, Next `:3000` (or `CAPTURE_BASE_URL=http://localhost:3001`), `node apps/web/showcase/capture-portfolio.mjs`.

---

## Verified benchmark claims (source artifacts)

All figures below are from **frozen synthetic / development cohorts** in `experiments/output/` — **not** customer production performance. Scanned documents have materially lower line-level automation (see sealed `by_format`).

| Claim | Value | Source field | Cohort / note |
|-------|-------|--------------|---------------|
| Incorrect automatic readiness | **0** | `incorrect_automatic_readiness` | Readiness eval — **n = 297** documents |
| Automation coverage (all docs) | **70.4%** (`0.7037`) | `automation_coverage_all` | Same **297**-doc readiness eval |
| Operationally eligible invoices | **97** | `operationally_eligible_invoices` | Subset of readiness eval |
| Eligible invoice automation | **66.0%** (`0.6598`) | `automation_coverage_eligible` | **97** eligible invoices only — do **not** divide by 297 |
| Digital PDF critical-field F1 | **0.952** | `by_format.digital_pdf.critical_field_f1` | `phase5d_sealed_evaluation.json` |
| Scan PNG critical-field F1 | **0.575** | `by_format.synthetic_scan_png.critical_field_f1` | Same sealed eval; `scan_default_review_required` policy |

Public copies for static UI: `apps/web/public/benchmarks/phase5d_readiness.json`, `phase5d_sealed.json`. Full JSON remains gitignored under `experiments/output/` — mount read-only in dev/docker for live Evaluation Lab.

---

## Security & publication hygiene

| Finding | Severity | Mitigation |
|---------|----------|------------|
| `D:\Prism\.env` present locally | **Blocker if committed** | Listed in `.gitignore`; use `.env.example` only in repo |
| `storage/` tenant files | **Private data** | Gitignored; demo synthetic only for portfolio |
| `experiments/output/` | **Large / internal eval** | Gitignored; public summaries in `public/benchmarks/` |
| Showcase snapshot | **Scrubbed** | Demo email `portfolio-demo@example.com`; tokens/passwords stripped; paths redacted |
| `docker/compose.dev.yml` dev passwords | **Low (local only)** | Documented dev credentials — not for production |
| JWT dev secret length | **Low** | Pytest warns HMAC &lt; 32 bytes — rotate for any real deployment |
| Odoo integration in demo | **Controlled** | Showcase read-only; live stack uses read-only vendor bill sync label in UI |

**Before first public push:** `git init` (or confirm remote), verify `git status` excludes `.env`, `storage/`, `experiments/output/`, `apps/web/.next/`, `apps/web/.showcase/`.

---

## Phase 6 deliverables (unchanged)

| # | Deliverable | Location |
|---|-------------|----------|
| 1 | UI/UX polish + Approvals | `apps/web`, `/approvals` |
| 2 | Document review workspace | `ReviewWorkspace.tsx` |
| 3 | Synthetic demo data | `scripts/seed_phase6_demo.py` |
| 4 | Recorded showcase | `public/showcase/fixtures/snapshot.json`, `npm run build:showcase` |
| 5 | Portfolio landing | `/portfolio` |
| 6 | Docs | `README.md`, `docs/BENCHMARK_REPORT.md`, `docs/SHOWCASE.md`, `docs/architecture.md` |
| 7 | Screenshots | `docs/evidence/portfolio-screenshots/` |
| 8 | Pages workflow (template) | `.github/workflows/showcase-pages.yml` |

---

## Release readiness

| Dimension | Status |
|-----------|--------|
| Portfolio demonstration | **Ready** |
| Static GitHub Pages showcase | **Ready** (artifact + nested base path) |
| Live ERP E2E | **Verified** (`phase4b_fresh_integration.json` when mounted) |
| Production scan-only AP automation | **Not ready** (Phase 5D limits) |
| Public git publish | **Ready after repo init + secret scan on first commit** |

---

## Upwork portfolio

**Title:** PRISM — AI Document Intelligence & Governed ERP Automation for Industrial Procurement

**Limitations:** Synthetic benchmarks only; scan line automation bounded; showcase is recorded demonstration, not multi-tenant SaaS.

---

## Phase 7+

Not started. **No commit, push, or deploy without explicit authorization.**