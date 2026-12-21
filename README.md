# PRISM

**Purchase document intelligence for industrial procurement** — extract supplier invoices, match entities, reconcile three-way, and sync to Odoo only after human approval.

![Overview](docs/evidence/portfolio-screenshots/01-overview.png)

> Screenshots are captured from the local workspace. Re-run `apps/web/showcase/capture-portfolio.mjs` after UI changes.

---

## Problems solved

- Manual keying of PDF invoices into ERP
- SKU/description drift between supplier documents and catalog
- PO / receipt / invoice mismatches discovered too late
- Ungoverned ERP writes from automation

PRISM provides **evidence-based extraction**, **catalog-aware matching**, **reconciliation with exceptions**, and **authorization-gated ERP sync**.

---

## Technology stack

| Layer | Tech |
|-------|------|
| Frontend | Next.js 15, React 19, Tailwind 4 |
| API | FastAPI, SQLAlchemy, Pydantic |
| Workers | Celery, Redis |
| Database | PostgreSQL 16 |
| Intelligence | pdfplumber, Tesseract OCR, hybrid matchers |
| ERP | Odoo 18 (XML-RPC) |

See [docs/architecture.md](docs/architecture.md).

---

## Verified engineering benchmarks (synthetic)

| Area | Highlight | Source |
|------|-----------|--------|
| Digital PDF critical F1 | **0.952** (n=40) | `phase5d_sealed_evaluation.json` |
| Incorrect auto-readiness | **0** / 297 docs | `phase5d_readiness_evaluation.json` |
| Eligible invoice automation | **66%** of **97** eligible invoices | `automation_coverage_eligible` (not the 297-doc denominator) |
| Live ERP E2E | 1 new draft bill | `phase4b_fresh_integration.json` |

Full tables: [docs/BENCHMARK_REPORT.md](docs/BENCHMARK_REPORT.md)

**Not claimed:** production customer SLAs; unattended scan-only AP.

---

## Functional capabilities

- Document upload with duplicate fingerprinting
- Hybrid PDF + OCR extraction with confidence and sources
- Review workspace (side-by-side preview, editable lines, matching)
- Three-way reconciliation and exception assignment
- Approval workflow + ERP outbox with explicit authorization
- Analytics & Evaluation Lab (artifact-driven metrics)

### Deferred / limited

- High-accuracy **camera scan** line automation (review-required by default)
- Semantic embedding matcher (disabled in frozen config)
- Multi-tenant cloud deployment & billing (local/dev focus)

---

## Local installation

### Prerequisites

- Python 3.13+, Node 20+, Docker Desktop

### Stack

```powershell
cd D:\Prism
docker compose -f docker/compose.dev.yml up -d
docker compose -f docker/odoo/docker-compose.yml up -d
py -3.13 -m venv .venv
.\.venv\Scripts\pip install -e ./apps/intelligence -e ./apps/api -e ./apps/workers
$env:PYTHONPATH="apps/api/src;apps/intelligence/src;apps/workers/src"
$env:DATABASE_URL="postgresql+psycopg://prism:prism_dev_only@127.0.0.1:5433/prism"
.\.venv\Scripts\python.exe scripts\seed_dev.py
.\.venv\Scripts\python.exe scripts\seed_phase6_demo.py
cd apps\web
npm install
npm run dev
```

| URL | Purpose |
|-----|---------|
| https://ibrahem-ali-99.github.io/PRISM/portfolio/ | **Public recorded showcase** (GitHub Pages) |
| http://localhost:3000/portfolio | Portfolio landing (local) |
| http://localhost:3000/login | Workspace (admin@prism-demo.example.com / ChangeMe123!) |
| http://127.0.0.1:8000/health | API |
| http://127.0.0.1:8069 | Odoo |

### Portfolio showcase (recorded)

```powershell
.\.venv\Scripts\python.exe scripts\record_showcase_snapshot.py
cd apps\web
$env:NEXT_PUBLIC_SHOWCASE_MODE="1"
npm run dev
```

Details: [docs/SHOWCASE.md](docs/SHOWCASE.md)

---

## Demonstration walkthrough

[docs/DEMO_WALKTHROUGH.md](docs/DEMO_WALKTHROUGH.md)

---

## Reproducible evaluation

```powershell
$env:PYTHONPATH="apps/api/src;apps/intelligence/src;apps/workers/src"
.\.venv\Scripts\python.exe experiments\run_phase5d_readiness_evaluation.py
$env:PRISM_EVAL_PHASE5D="1"
.\.venv\Scripts\python.exe experiments\run_phase5d_sealed_evaluation.py
.\.venv\Scripts\python.exe -m pytest apps/api/tests apps/workers/tests apps/intelligence/tests -q
```

---

## Security & reliability

- JWT auth, tenant-scoped queries
- Approval blocked when `requires_human_intervention`
- ERP `authorize` step before `process_sync_operation`
- Idempotency keys on sync operations (see ERP tests)

---

## Project status

[PRISM_STATUS.md](PRISM_STATUS.md) — phase history and release readiness.

---

## Suggested Upwork portfolio title

**PRISM — AI Document Intelligence & Governed ERP Automation for Industrial Procurement**

### Evidence-backed bullets (portfolio description)

- Built hybrid PDF/OCR extraction with **0.952 digital critical F1** on an independent sealed cohort (n=40).
- Achieved **0 incorrect automatic approval** decisions across 297-document readiness evaluation.
- Delivered genuine **Odoo 18** integration: authorized sync creates a verifiable draft vendor bill with readback.
- Implemented three-way reconciliation, exception workflow, and reviewer/approver segregation.

### Remaining limitations

- Synthetic scan extraction **~0.57 F1** — manual review default for scans.
- Showcase mode is read-only; live demo requires local stack.
- Line-item completeness on degraded scans remains weak.

**Release readiness:** Portfolio demonstration **ready**; unattended production scan AP **not ready**.