"""End to end on the live local stack using the worker's extraction output, with no field overrides.

Fresh Odoo PO -> upload -> Celery extraction -> reconcile -> approve -> authorize -> draft bill -> replay checks.
If reconciliation blocks because no lines were extracted, the block is recorded and the lines are then entered
through the review API, as a reviewer would.
"""

from __future__ import annotations

import io
import json
import sys
import time
import uuid
from pathlib import Path

import httpx
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps" / "api" / "src"))
sys.path.insert(0, str(ROOT / "experiments"))

from odoo_phase4b import authenticate_admin, count_draft_vendor_bills, create_fresh_po_with_partial_receipt  # noqa: E402
from run_phase4b_fresh_integration import API, _login  # noqa: E402
from sqlalchemy import select  # noqa: E402
from prism_api.db import SessionLocal  # noqa: E402
from prism_api.models import (  # noqa: E402
    Document, ExceptionSeverity, JobStatus, ProcessingJob, ReconciliationExceptionRecord, User, UserRole,
)
from prism_api.services.approval import approve_reconciliation, submit_for_approval  # noqa: E402
from prism_api.services.catalog_sync import run_odoo_catalog_sync  # noqa: E402
from prism_api.services.erp_sync_authorization import authorize_erp_sync  # noqa: E402
from prism_api.services.erp_vendor_bill import process_sync_operation  # noqa: E402
from prism_api.services.purchase_sync import run_odoo_purchase_sync  # noqa: E402
from prism_api.services.reconciliation import ensure_default_tolerance_policy, reconcile_document  # noqa: E402
from prism_intelligence.calibration import assess_approval_readiness  # noqa: E402

OUT = ROOT / "experiments" / "output" / "phase9_e2e_release.json"


def _invoice_pdf(invoice_no: str, po_name: str) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=letter)
    y = 738
    for line in [
        "TAX INVOICE", "Vendor: Acme Supplies LLC", "Date: 2026-12-22", f"Invoice #: {invoice_no}",
        f"PO Reference: {po_name}", "", "Line items:",
        "1. WIDGET-A  Qty 10  Unit $12.50  Total $125.00",
        "2. WIDGET-B  Qty 2  Unit $25.00  Total $50.00",
        "", "Subtotal: $175.00", "Tax: $0.00", "Total Due: $175.00 USD",
    ]:
        c.drawString(54, y, line)
        y -= 14
    c.save()
    return buf.getvalue()


def main() -> None:
    uid, models = authenticate_admin()
    scenario = create_fresh_po_with_partial_receipt(models, uid)
    db = SessionLocal()
    admin = db.scalar(select(User).where(User.email == "admin@prism-demo.example.com"))
    reviewer = db.scalar(select(User).where(User.tenant_id == admin.tenant_id, User.role == UserRole.REVIEWER))
    tenant_id = admin.tenant_id
    run_odoo_catalog_sync(db, tenant_id)
    run_odoo_purchase_sync(db, tenant_id)
    ensure_default_tolerance_policy(db, tenant_id)
    db.commit()

    report: dict = {"po_name": scenario["po_name"], "field_overrides": False, "steps_completed": []}

    def _finish(stopped_at: str | None = None) -> None:
        report["stopped_at"] = stopped_at
        OUT.write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
        print(json.dumps(report, indent=2, default=str))

    invoice_no = f"INV-E2E-{uuid.uuid4().hex[:8]}"
    pdf = _invoice_pdf(invoice_no, scenario["po_name"])
    started = time.perf_counter()
    with httpx.Client(base_url=API, timeout=120.0) as client:
        client.headers["Authorization"] = f"Bearer {_login(client)}"
        files = {"file": (f"{invoice_no}.pdf", pdf, "application/pdf")}
        response = client.post("/api/v1/documents/upload", files=files)
        response.raise_for_status()
        document_id = uuid.UUID(response.json()["id"])

        job = db.scalar(select(ProcessingJob).where(ProcessingJob.document_id == document_id)
                        .order_by(ProcessingJob.created_at.desc()))
        for _ in range(90):
            db.refresh(job)
            if job.status in {JobStatus.SUCCEEDED, JobStatus.FAILED}:
                break
            time.sleep(1)
        report["celery_job_status"] = job.status.value
        report["upload_to_job_complete_seconds"] = round(time.perf_counter() - started, 2)
        if job.status != JobStatus.SUCCEEDED:
            return _finish("async_processing")

        again = client.post("/api/v1/documents/upload", files=files)
        report["reupload"] = {"status_code": again.status_code,
                              "duplicate_ingestion": again.json().get("duplicate_ingestion"),
                              "same_document": again.json().get("id") == str(document_id)}
    report["steps_completed"].append("async_extraction")

    doc = db.get(Document, document_id)
    db.refresh(doc)
    payload = doc.review_payload or {}
    report["extracted_fields"] = {k: v.get("value") for k, v in (payload.get("fields") or {}).items()
                                  if isinstance(v, dict)}
    report["extracted_line_items"] = payload.get("line_items")

    run = reconcile_document(db, document_id, tenant_id)
    db.commit()
    report["reconciliation_outcome"] = run.outcome.value if run else None
    if run and run.outcome.value == "blocked" and not payload.get("line_items"):
        report["blocked_reasons"] = [e.message for e in db.scalars(select(ReconciliationExceptionRecord).where(
            ReconciliationExceptionRecord.reconciliation_run_id == run.id,
            ReconciliationExceptionRecord.severity == ExceptionSeverity.CRITICAL))]
        widget_a = {"sku": "WIDGET-A", "qty": 10, "unit_price": 12.5}
        attempts = {
            "partial_lines": [widget_a],
            # Matches the subtotal, but bills 4 units of an item with only 2 received.
            "quantity_over_received": [widget_a, {"sku": "WIDGET-B", "qty": 4, "unit_price": 12.5}],
            "correct_lines": [widget_a, {"sku": "WIDGET-B", "qty": 2, "unit_price": 25}],
        }
        with httpx.Client(base_url=API, timeout=120.0) as client:
            client.headers["Authorization"] = f"Bearer {_login(client)}"
            report["reviewer_attempts"] = {}
            for name, lines in attempts.items():
                client.patch(f"/api/v1/documents/{document_id}/review",
                             json={"fields": payload["fields"], "line_items": lines, "notes": name}).raise_for_status()
                client.post(f"/api/v1/documents/{document_id}/entity-matching/run").raise_for_status()
                db.expire_all()
                run = reconcile_document(db, document_id, tenant_id)
                db.commit()
                report["reviewer_attempts"][name] = run.outcome.value
                if name != "correct_lines" and run.outcome.value != "blocked":
                    return _finish(f"unsafe_outcome:{name}")
        report["reviewer_entered_lines"] = True
        report["reconciliation_outcome_after_correction"] = run.outcome.value
    db.refresh(doc)
    readiness = assess_approval_readiness(doc.review_payload, require_reconciliation=False)
    report["readiness_reasons"] = readiness.reasons
    if not run or run.outcome.value not in {"passed", "warning"}:
        return _finish("reconciliation")
    report["steps_completed"].append("reconciliation")

    before = count_draft_vendor_bills(models, uid)
    submitted = submit_for_approval(db, tenant_id=tenant_id, reconciliation_run_id=run.id,
                                    reviewer_user_id=reviewer.id, reviewer_role=UserRole.REVIEWER)
    db.commit()
    _, operation = approve_reconciliation(db, tenant_id=tenant_id, approval_id=submitted.id,
                                          approver_user_id=admin.id, approver_role=UserRole.ADMIN)
    db.commit()
    try:
        process_sync_operation(db, operation.id, tenant_id)
        report["erp_write_blocked_before_authorization"] = False
    except PermissionError as exc:
        report["erp_write_blocked_before_authorization"] = "sync_not_authorized" in str(exc)
    db.commit()
    authorize_erp_sync(db, tenant_id=tenant_id, operation_id=operation.id,
                       actor_user_id=admin.id, actor_role=UserRole.ADMIN)
    db.commit()
    process_sync_operation(db, operation.id, tenant_id)
    db.commit()
    db.refresh(operation)
    after_first = count_draft_vendor_bills(models, uid)
    try:
        process_sync_operation(db, operation.id, tenant_id)
        db.commit()
    except Exception as exc:  # noqa: BLE001 - a refusal to replay is an acceptable outcome
        db.rollback()
        report["replay_refused"] = type(exc).__name__
    after_replay = count_draft_vendor_bills(models, uid)
    readback = operation.readback_payload or {}
    report.update(
        operation_status=operation.status.value,
        erp_external_id=operation.erp_external_id,
        draft_bills_created=after_first - before,
        additional_bills_after_replay=after_replay - after_first,
        bill_state=readback.get("state"),
        bill_amount_untaxed=readback.get("amount_untaxed"),
        bill_line_count=len(readback.get("lines") or []),
    )
    report["steps_completed"].append("authorized_draft_bill")
    _finish()


if __name__ == "__main__":
    main()
