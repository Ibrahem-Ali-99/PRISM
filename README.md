# PRISM

**Purchase document intelligence for industrial procurement** — extract supplier invoices, match entities, reconcile three-way, and sync to Odoo only after human approval.

![Overview](docs/evidence/portfolio-screenshots/01-overview.png)

> Screenshots are captured from the recorded demo (synthetic data). After UI changes, re-capture them as described in [docs/SHOWCASE.md](docs/SHOWCASE.md#screenshots).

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

## Benchmarks (synthetic data)

**Release status: not ready as general invoice automation.**

Unseen data, code frozen before generation (2026-12-22, before the fixes below):

| Cohort | Digital field F1 | Digital line F1 | Valid digital automated | Incorrect auto-ready |
|--------|------------------|-----------------|-------------------------|----------------------|
| New suppliers, familiar templates (n=210) | 1.000 | 0.364 | 70/70 | **35/70** |
| Unseen layouts and conventions (n=216) | 0.295 | 0.000 | 0/86 | 0/0 |

The 35 incorrect cases had no extracted lines. The corrective release blocks them; re-scored on the same, now seen,
cohort it automates 35/70 with 0 incorrect.

Familiar templates the extractors were developed against (regression figures, corrective release):

| Claim | Previously published (superseded) | Corrected |
|-------|-----------------------------------|-----------|
| Automation, all documents | 70.4% of 297 | 65.7% (195/297) |
| Automation, eligible invoices | 66% of 97 | 63.6% (56/88) |
| Incorrect auto-ready | 0 / 297, header fields only | 0/195, including line items (published code: 1/209) |
| Digital PDF critical-field F1 | 0.952 (n=40) | 0.952; line items were 0.000 on the published code |

Details, earlier results and their limits: [docs/BENCHMARK_REPORT.md](docs/BENCHMARK_REPORT.md)

**Not claimed:** general-purpose invoice automation, scanned-document automation, production SLAs.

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

- Python 3.13+, Node 22+, Docker Desktop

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
```

Tests: run them against temporary containers, not the development database; see
[docs/development.md](docs/development.md#tests-without-touching-the-development-database).

---

## Security & reliability

- JWT auth, tenant-scoped queries
- Approval blocked when `requires_human_intervention`
- ERP `authorize` step before `process_sync_operation`; changing a document after approval revokes the approval
- The draft bill is built from the approved invoice lines, then read back and compared. Approvals made before this
  check must be approved again
- Freight, or a line total that is not quantity × unit price, stops the send. Tax comes from the purchase order line
- Idempotency keys on sync operations (see ERP tests)

---

## Project status

[PRISM_STATUS.md](PRISM_STATUS.md) — release readiness and limitations.

---

## Suggested Upwork portfolio title

**PRISM — AI Document Intelligence & Governed ERP Automation for Industrial Procurement**

### Evidence-backed bullets (portfolio description)

- Built a hybrid PDF/OCR invoice pipeline with catalog matching and three-way reconciliation, evaluated on frozen synthetic cohorts.
- Delivered **Odoo 18** integration: authorized sync creates a draft vendor bill with readback, without duplicates on replay. A send changes no Odoo company, partner or user record. The Odoo integration user needs an email address; without one, the send stops before any bill is created.
- Implemented exception workflow and reviewer/approver segregation.

### Remaining limitations

- Extraction is template-specific and does not generalize to unseen layouts.
- Releases before the corrective release passed invoices with missing or misread lines; do not use them.
- Scanned documents require review; the worker image has no Tesseract.
- Showcase mode is read-only; live demo requires local stack.
- Not verified on a real Odoo: global tax rounding, foreign currency, several taxes per line, other units of measure.

**Release readiness:** Suitable only as a template-specific demonstration; **not** general invoice automation.