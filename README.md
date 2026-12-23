# PRISM

**Purchase document intelligence for industrial procurement.** PRISM reads supplier invoices, checks them against purchase orders and goods receipts, and creates a draft vendor bill in Odoo only after a person approves and authorizes it.

[**Open the interactive preview**](https://ibrahem-ali-99.github.io/PRISM/)

![Overview](docs/evidence/portfolio-screenshots/01-overview.png)

## 500-invoice benchmark

| Measure | Result |
|---------|--------|
| Key fields read correctly | 3,992 / 4,000 |
| Planted errors caught | 100 / 100, 0 wrongly cleared |
| Valid invoices that became exact Odoo bills | 399 / 400 |
| Bills matched to the cent | 399 / 399, USD 7.34M in total |
| Upload to draft bill, median | about 1.2 s |

400 valid test invoices and 100 with planted errors on two supplier layouts, run through the API, worker and Odoo 18.
[Method, limits and raw results](docs/evidence/validation/e2e_500_after_fix/README.md), including the one upload that
was lost and [how it was fixed](docs/evidence/validation/upload_reliability.md).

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

## Earlier evaluation cohorts

All test documents are generated. **Release status: not ready as general invoice automation.**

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
| https://ibrahem-ali-99.github.io/PRISM/ | Public preview (GitHub Pages) |
| http://localhost:3000/ | Landing page (local) |
| http://localhost:3000/login | Workspace (admin@prism-demo.example.com / ChangeMe123!, local development only) |
| http://127.0.0.1:8000/health | API |
| http://127.0.0.1:8069 | Odoo |

The public preview is built from a snapshot of real pipeline results; see [docs/SHOWCASE.md](docs/SHOWCASE.md).

---

## Walkthrough

[docs/WALKTHROUGH.md](docs/WALKTHROUGH.md)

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

## Limitations

- Extraction is template-specific and does not generalize to unseen layouts.
- Releases before the corrective release passed invoices with missing or misread lines; do not use them.
- Scanned documents require review; the worker image has no Tesseract.
- The public preview is read-only; processing documents needs the local stack.
- Not verified on a real Odoo: global tax rounding, foreign currency, several taxes per line, other units of measure.

PRISM is template-specific and keeps a person in the loop. It is **not** general invoice automation.