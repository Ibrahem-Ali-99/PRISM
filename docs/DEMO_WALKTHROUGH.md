# PRISM end-to-end demonstration walkthrough

**Audience:** Technical buyers and operations leaders  
**Data:** Synthetic industrial demo (`[SYNTHETIC DEMO]` filenames) unless noted

## Story arc

1. **Upload** a supplier invoice PDF (Documents → upload).
2. **Extract** header fields and lines (Celery job → Extraction Review).
3. **Match** vendor and SKUs to catalog (Run entity matching).
4. **Reconcile** against PO and goods receipt (Reconciliation → run).
5. **Exception** if price or quantity variance (Exceptions queue).
6. **Approve** reconciliation (Reviewer submit → Admin approve on Approvals).
7. **Authorize** ERP sync (Integrations → ERP operations → Authorize).
8. **Verify** draft vendor bill in Odoo and readback in PRISM.
9. **Audit** duplicate upload blocked and audit log entry.

## What stops a send

- The draft bill has exactly the approved invoice's lines, and is read back and compared. A difference leaves the
  operation `uncertain` for a person.
- Freight, or a line total that is not quantity × unit price, stops the send before any bill.
- Tax comes from the purchase order line. If it does not give the invoice's tax exactly, the send stops.
- Changing a document after approval revokes the approval: reconcile and approve again. Approvals made before the ERP
  fixes (PR #6) must also be approved again.
- Not verified on a real Odoo: global tax rounding, foreign currency, several taxes per line, other units of measure.

See [architecture.md](architecture.md) for how to resolve an `uncertain` operation.

## Scripted live path (Odoo required)

```powershell
cd D:\Prism
$env:PYTHONPATH="apps/api/src;apps/intelligence/src;apps/workers/src"
$env:DATABASE_URL="postgresql+psycopg://prism:prism_dev_only@127.0.0.1:5433/prism"
.\.venv\Scripts\python.exe experiments\run_phase4b_fresh_integration.py
```

Evidence: `experiments/output/phase4b_fresh_integration.json`

This script injects hand-written invoice fields after upload, so it exercises ERP sync, not extraction. For a run that
keeps the extractor output, use `experiments/run_phase9_e2e_unmodified_extraction.py`.

## Recorded public demo

Use `NEXT_PUBLIC_SHOWCASE_MODE=1` and fixtures from `scripts/record_showcase_snapshot.py` — no live ERP writes.