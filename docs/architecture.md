# PRISM architecture

```mermaid
flowchart LR
  subgraph ingest [Ingestion]
    UI[Next.js workspace]
    API[FastAPI]
    Q[Redis queue]
    W[Celery worker]
  end
  subgraph intel [Intelligence]
    HY[Hybrid extraction pipeline]
    EM[Hybrid entity matcher]
    RC[Reconciliation engine]
  end
  subgraph data [Data]
    PG[(PostgreSQL)]
    ST[Object storage]
  end
  subgraph erp [ERP]
    OD[Odoo XML-RPC]
  end
  UI --> API
  API --> PG
  API --> Q
  Q --> W
  W --> HY
  HY --> ST
  W --> PG
  API --> EM
  API --> RC
  API --> OD
  W --> OD
```

## Components

| Layer | Responsibility |
|-------|----------------|
| **apps/web** | Tenant UI: documents, review workspace, reconciliation, approvals, integrations |
| **apps/api** | Auth, uploads, review PATCH, catalog sync, reconciliation runs, approval workflow, ERP outbox |
| **apps/workers** | Async `process_document` — extraction, entity resolution hooks |
| **apps/intelligence** | PDF/OCR pipeline, calibration/readiness, matching, validation |
| **PostgreSQL** | Tenants, documents, jobs, catalog, reconciliation, approvals, ERP sync operations |
| **Redis** | Celery broker |
| **Odoo** | Purchase orders, receipts, draft vendor bills (authorization-gated). A send also sets placeholder email addresses on the company, its partner and the `admin` and `prism_integration` users |

## Safety gates

1. **Extraction readiness** — field confidence, validation blockers, scan policy (`calibration.py`).
2. **Entity matching** — conflict/ambiguous suppliers do not auto-ready.
3. **Reconciliation** — exceptions workflow before approval.
4. **Approval** — reviewer submit, admin approve; blocks if `requires_human_intervention`.
5. **ERP sync** — explicit `authorize_erp_sync`; idempotency keys on operations. An authorization covers one approval: revocation or re-approval clears it (kept in the approval audit trail), and the worker rechecks both under lock before writing. An operation whose write may have reached Odoo becomes `uncertain`: retries only look for the bill by its `PRISM-…` reference and never create another. If none is found, check Odoo by hand.

## Portfolio showcase mode

Static fixture transport (`apps/web/src/showcase/`) serves recorded JSON from `public/showcase/fixtures/snapshot.json`. No live mutations or ERP writes when `NEXT_PUBLIC_SHOWCASE_MODE=1`.