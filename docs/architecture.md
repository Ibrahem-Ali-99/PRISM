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
| **Odoo** | Purchase orders, receipts, draft vendor bills (authorization-gated). A send changes no company, partner or user record. The `prism_integration` user needs an email address (set when the user is created); without one, the send stops before any bill is created |

## Safety gates

1. **Extraction readiness** — field confidence, validation blockers, scan policy (`calibration.py`).
2. **Entity matching** — conflict/ambiguous suppliers do not auto-ready.
3. **Reconciliation** — exceptions workflow before approval.
4. **Approval** — reviewer submit, admin approve; blocks if `requires_human_intervention`.
5. **ERP sync** — explicit `authorize_erp_sync`; idempotency keys on operations. An authorization covers one approval: revocation or re-approval clears it (kept in the approval audit trail), and the worker rechecks both under lock before writing. An operation whose write may have reached Odoo becomes `uncertain`: retries only look for the bill by its `PRISM-…` reference and never create another. If none is found, resolve it by hand as below.

### Resolving an `uncertain` operation

There is no screen for this; use the API as an admin or integration user. Odoo calls time out after 60 seconds and are never resent, so a timed-out write ends up here.

1. `GET /api/v1/integrations/erp-operations` and note the operation's `id`, `idempotency_key` and `last_error`.
2. The bill's reference is `PRISM-` followed by the `idempotency_key` with each `:` replaced by `-`. In Odoo, look for a vendor bill on the purchase order.
   - A draft bill exists without that reference: set it as the bill's **Bill Reference**.
   - No bill exists: PRISM will not create one for this operation. Create the draft bill in Odoo, for the same vendor, with that reference.
3. If `sync_authorized_at` is empty, `POST /api/v1/integrations/erp-operations/{id}/authorize`.
4. `POST /api/v1/integrations/erp-operations/{id}/retry`. It only looks the bill up and links it; it writes nothing to Odoo.
5. Repeat step 1 to confirm the status is `succeeded`. The bill must still be a draft, and the invoice's approval must still be approved.

## Portfolio showcase mode

Static fixture transport (`apps/web/src/showcase/`) serves recorded JSON from `public/showcase/fixtures/snapshot.json`. No live mutations or ERP writes when `NEXT_PUBLIC_SHOWCASE_MODE=1`.