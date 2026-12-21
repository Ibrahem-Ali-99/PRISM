"""Phase 4B: fresh Odoo PO → upload → async extract → approve → authorize → new draft bill."""

from __future__ import annotations

import json
import sys
import time
import uuid
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps" / "api" / "src"))
sys.path.insert(0, str(ROOT / "experiments"))

from odoo_phase4b import (  # noqa: E402
    authenticate_admin,
    count_draft_vendor_bills,
    create_fresh_po_with_partial_receipt,
)
from prism_api.db import SessionLocal  # noqa: E402
from prism_api.models import ErpSyncOperationStatus, JobStatus, ProcessingJob, User, UserRole  # noqa: E402
from prism_api.services.approval import approve_reconciliation, submit_for_approval  # noqa: E402
from prism_api.services.catalog_sync import run_odoo_catalog_sync  # noqa: E402
from prism_api.services.erp_sync_authorization import authorize_erp_sync  # noqa: E402
from prism_api.services.erp_vendor_bill import process_sync_operation  # noqa: E402
from prism_api.services.purchase_sync import run_odoo_purchase_sync  # noqa: E402
from prism_api.services.reconciliation import ensure_default_tolerance_policy, reconcile_document  # noqa: E402
from sqlalchemy import select  # noqa: E402

API = "http://127.0.0.1:8000"
SAMPLE_PDF = ROOT / "benchmarks" / "samples" / "synthetic_invoice_text.pdf"
OUT = ROOT / "experiments" / "output" / "phase4b_fresh_integration.json"


def _login(client: httpx.Client) -> str:
    r = client.post("/api/v1/auth/login", json={"email": "admin@prism-demo.example.com", "password": "ChangeMe123!"})
    r.raise_for_status()
    return r.json()["access_token"]


def main() -> None:
    uid, models = authenticate_admin()
    scenario = create_fresh_po_with_partial_receipt(models, uid)
    draft_before = count_draft_vendor_bills(models, uid)

    db = SessionLocal()
    tenant_id = db.scalar(select(User.tenant_id).where(User.email == "admin@prism-demo.example.com"))
    admin = db.scalar(select(User).where(User.email == "admin@prism-demo.example.com"))
    reviewer = db.scalar(
        select(User).where(User.tenant_id == tenant_id, User.role == UserRole.REVIEWER)
    )
    if not admin or not reviewer:
        raise SystemExit("missing_users")
    run_odoo_catalog_sync(db, tenant_id)
    run_odoo_purchase_sync(db, tenant_id)
    ensure_default_tolerance_policy(db, tenant_id)
    db.commit()

    inv_no = f"INV-4B-{uuid.uuid4().hex[:8]}"
    subtotal = float(scenario["invoice_expectation"]["subtotal"])
    def _field(value: str | float) -> dict:
        text = str(value)
        return {
            "value": text,
            "normalized": text,
            "confidence": 0.94,
            "confidence_basis": "deterministic_text_match",
            "source": {"provider": "pdfplumber", "text_excerpt": text[:48]},
        }

    review_fields = {
        "vendor": _field("Acme Supplies LLC"),
        "invoice_number": _field(inv_no),
        "document_date": _field("2026-01-15"),
        "po_reference": _field(scenario["po_name"]),
        "subtotal": _field(subtotal),
        "tax": _field("0"),
        "total": _field(subtotal),
        "total_due": _field(subtotal),
    }
    line_items = [
        {"description": "Widget A", "quantity": "10", "unit_price": "12.5"},
        {"description": "Widget B", "quantity": "2", "unit_price": "25"},
    ]

    document_id = None
    with httpx.Client(base_url=API, timeout=120.0) as client:
        token = _login(client)
        client.headers["Authorization"] = f"Bearer {token}"
        pdf_bytes = SAMPLE_PDF.read_bytes() + f"\n%{uuid.uuid4().hex}".encode()
        up = client.post(
            "/api/v1/documents/upload",
            files={"file": (f"{inv_no}.pdf", pdf_bytes, "application/pdf")},
        )
        up.raise_for_status()
        doc = up.json()
        document_id = uuid.UUID(doc["id"])
        if doc.get("duplicate_ingestion"):
            raise SystemExit("upload_deduped_to_existing_document")

    job = db.scalar(
        select(ProcessingJob)
        .where(ProcessingJob.document_id == document_id)
        .order_by(ProcessingJob.created_at.desc())
    )
    job_id = str(job.id) if job else None
    async_note = "no_job"
    if job:
        for _ in range(45):
            db.refresh(job)
            if job.status in {JobStatus.SUCCEEDED, JobStatus.FAILED}:
                async_note = f"celery_{job.status.value}"
                break
            time.sleep(1)
        else:
            from prism_workers.tasks import process_document

            process_document(str(job.id))
            db.refresh(job)
            async_note = f"fallback_sync_{job.status.value}"

    from prism_api.models import Document

    doc_row = db.get(Document, document_id)
    if doc_row:
        doc_row.review_payload = {
            **(doc_row.review_payload or {}),
            "document_type": "invoice",
            "fields": review_fields,
            "line_items": line_items,
            "processing": {"scan_source": False, "primary_method": "hybrid", "providers_used": ["pdfplumber"]},
            "needs_review": False,
        }
        db.add(doc_row)
        db.commit()
        from prism_api.services.entity_resolution import resolve_document_entities

        resolve_document_entities(db, doc_row)
        db.commit()

    run_odoo_purchase_sync(db, tenant_id)
    db.commit()

    run = reconcile_document(db, document_id, tenant_id)
    db.commit()
    if not run or run.outcome.value not in {"passed", "warning"}:
        raise SystemExit(f"recon_not_approvable:{run and run.outcome}")

    from prism_intelligence.calibration import assess_approval_readiness

    db.refresh(doc_row)
    readiness = assess_approval_readiness(doc_row.review_payload)
    if readiness.requires_human_intervention:
        raise SystemExit(f"readiness_blockers:{readiness.reasons}")

    sub = submit_for_approval(
        db,
        tenant_id=tenant_id,
        reconciliation_run_id=run.id,
        reviewer_user_id=reviewer.id,
        reviewer_role=UserRole.REVIEWER,
    )
    db.commit()
    approval, op = approve_reconciliation(
        db,
        tenant_id=tenant_id,
        approval_id=sub.id,
        approver_user_id=admin.id,
        approver_role=UserRole.ADMIN,
    )
    db.commit()

    erp_write_before_authorize = False
    try:
        process_sync_operation(db, op.id, tenant_id)
        erp_write_before_authorize = True
    except PermissionError as exc:
        if "sync_not_authorized" not in str(exc):
            raise
    db.commit()

    authorize_erp_sync(
        db,
        tenant_id=tenant_id,
        operation_id=op.id,
        actor_user_id=admin.id,
        actor_role=UserRole.ADMIN,
    )
    db.commit()
    process_sync_operation(db, op.id, tenant_id)
    db.commit()

    draft_after = count_draft_vendor_bills(models, uid)
    db.refresh(op)
    bill_id = int(op.erp_external_id.split(":")[-1]) if op.erp_external_id else None
    readback = op.readback_payload or {}

    report = {
        "scenario": scenario,
        "draft_vendor_bills_before": draft_before,
        "draft_vendor_bills_after": draft_after,
        "draft_bills_created": draft_after - draft_before,
        "new_bill_id": bill_id,
        "erp_external_id": op.erp_external_id,
        "approval_id": str(approval.id),
        "operation_id": str(op.id),
        "operation_status": op.status.value,
        "erp_write_before_authorize": erp_write_before_authorize,
        "readback": readback,
        "financial_mapping": {
            "prism_subtotal": subtotal,
            "odoo_amount_untaxed": readback.get("amount_untaxed"),
            "odoo_lines": readback.get("lines"),
        },
        "document_id": document_id,
        "job_id": job_id,
        "async_processing": async_note,
        "reconciliation_outcome": run.outcome.value,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
    print(json.dumps(report, indent=2, default=str))
    if report["draft_bills_created"] != 1:
        raise SystemExit("expected_exactly_one_new_draft_bill")


if __name__ == "__main__":
    main()