"""Reconciliation approval workflow — separate reviewer vs approver."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from prism_api.models import (
    ApprovalAuditEvent,
    ApprovalStatus,
    Document,
    DocumentExtraction,
    ErpSyncOperation,
    ErpSyncOperationStatus,
    ReconciliationApproval,
    ReconciliationOutcome,
    ReconciliationRun,
    ReconciliationRunStatus,
    SupplierInvoice,
    UserRole,
)
from prism_api.services.erp_sync_authorization import clear_sync_authorization


def _canonical_hash(payload: dict) -> str:
    blob = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def build_transaction_payload(db: Session, *, run: ReconciliationRun, invoice: SupplierInvoice) -> dict:
    ext_version = db.scalar(
        select(DocumentExtraction.version)
        .join(Document, Document.id == DocumentExtraction.document_id)
        .where(Document.id == invoice.document_id)
        .order_by(DocumentExtraction.version.desc())
        .limit(1)
    )
    return {
        "supplier_invoice_id": str(invoice.id),
        "reconciliation_run_id": str(run.id),
        "outcome": run.outcome.value if run.outcome else None,
        "invoice_number": invoice.invoice_number,
        "currency": invoice.currency,
        "subtotal": str(invoice.subtotal),
        "grand_total": str(invoice.grand_total),
        "extraction_version": ext_version,
        "reconciliation_result": run.result_payload,
    }


def invalidate_approvals_for_invoice(db: Session, supplier_invoice_id: UUID, tenant_id: UUID) -> int:
    result = db.execute(
        update(ReconciliationApproval)
        .where(
            ReconciliationApproval.supplier_invoice_id == supplier_invoice_id,
            ReconciliationApproval.tenant_id == tenant_id,
            ReconciliationApproval.status.in_([ApprovalStatus.PENDING, ApprovalStatus.APPROVED]),
        )
        .values(status=ApprovalStatus.REVOKED, revoked_at=datetime.now(UTC))
    )
    # Approvals before operations: the worker takes its locks in the same order.
    operations = db.scalars(
        select(ErpSyncOperation)
        .where(
            ErpSyncOperation.supplier_invoice_id == supplier_invoice_id,
            ErpSyncOperation.tenant_id == tenant_id,
            ErpSyncOperation.status != ErpSyncOperationStatus.SUCCEEDED,
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    for op in operations:
        clear_sync_authorization(db, op)
    return result.rowcount or 0


def submit_for_approval(
    db: Session,
    *,
    tenant_id: UUID,
    reconciliation_run_id: UUID,
    reviewer_user_id: UUID,
    reviewer_role: UserRole,
) -> ReconciliationApproval:
    if reviewer_role not in {UserRole.REVIEWER, UserRole.ADMIN}:
        raise PermissionError("reviewer_role_required")
    run = db.get(ReconciliationRun, reconciliation_run_id)
    if not run or run.tenant_id != tenant_id:
        raise ValueError("run_not_found")
    if run.status != ReconciliationRunStatus.SUCCEEDED:
        raise ValueError("run_not_succeeded")
    if run.outcome not in {ReconciliationOutcome.PASSED, ReconciliationOutcome.WARNING}:
        raise ValueError("outcome_not_approvable")
    inv = db.get(SupplierInvoice, run.supplier_invoice_id)
    if not inv:
        raise ValueError("invoice_not_found")
    document = db.get(Document, inv.document_id) if inv.document_id else None
    if document and isinstance(document.review_payload, dict):
        readiness = document.review_payload.get("approval_readiness") or {}
        if readiness.get("requires_human_intervention"):
            raise ValueError("document_requires_human_review")
    payload = build_transaction_payload(db, run=run, invoice=inv)
    h = _canonical_hash(payload)
    existing = db.scalar(
        select(ReconciliationApproval).where(
            ReconciliationApproval.reconciliation_run_id == run.id,
            ReconciliationApproval.tenant_id == tenant_id,
            ReconciliationApproval.status == ApprovalStatus.PENDING,
        )
    )
    if existing:
        return existing
    row = ReconciliationApproval(
        tenant_id=tenant_id,
        supplier_invoice_id=inv.id,
        reconciliation_run_id=run.id,
        status=ApprovalStatus.PENDING,
        reviewer_user_id=reviewer_user_id,
        transaction_payload_hash=h,
        transaction_payload=payload,
        extraction_version=payload.get("extraction_version"),
        reconciliation_run_created_at=run.created_at,
    )
    db.add(row)
    db.flush()
    db.add(
        ApprovalAuditEvent(
            tenant_id=tenant_id,
            approval_id=row.id,
            actor_user_id=reviewer_user_id,
            action="submitted",
            details={"payload_hash": h},
        )
    )
    return row


def approve_reconciliation(
    db: Session,
    *,
    tenant_id: UUID,
    approval_id: UUID,
    approver_user_id: UUID,
    approver_role: UserRole,
    note: str | None = None,
) -> tuple[ReconciliationApproval, ErpSyncOperation]:
    if approver_role != UserRole.ADMIN:
        raise PermissionError("admin_approver_required")
    row = db.get(ReconciliationApproval, approval_id)
    if not row or row.tenant_id != tenant_id:
        raise ValueError("approval_not_found")
    if row.status != ApprovalStatus.PENDING:
        raise ValueError("approval_not_pending")
    if row.reviewer_user_id == approver_user_id:
        raise PermissionError("reviewer_approver_must_differ")
    run = db.get(ReconciliationRun, row.reconciliation_run_id)
    if not run or run.status == ReconciliationRunStatus.STALE:
        raise ValueError("reconciliation_stale")
    inv = db.get(SupplierInvoice, row.supplier_invoice_id)
    if not inv:
        raise ValueError("invoice_not_found")
    fresh_payload = build_transaction_payload(db, run=run, invoice=inv)
    if _canonical_hash(fresh_payload) != row.transaction_payload_hash:
        raise ValueError("payload_changed_since_submission")

    row.status = ApprovalStatus.APPROVED
    row.approver_user_id = approver_user_id
    row.decided_at = datetime.now(UTC)
    row.note = note
    db.add(
        ApprovalAuditEvent(
            tenant_id=tenant_id,
            approval_id=row.id,
            actor_user_id=approver_user_id,
            action="approved",
            details={"note": note},
        )
    )
    idempotency_key = f"vendor_bill:{tenant_id}:{inv.id}"
    db.flush()  # approval row first, then the operation row: same lock order as revocation
    existing_op = db.scalar(
        select(ErpSyncOperation)
        .where(
            ErpSyncOperation.tenant_id == tenant_id,
            ErpSyncOperation.idempotency_key == idempotency_key,
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if existing_op:
        if existing_op.status != ErpSyncOperationStatus.SUCCEEDED:
            clear_sync_authorization(db, existing_op, actor_user_id=approver_user_id)
            existing_op.approval_id = row.id
            # An uncertain write stays uncertain: a new approval does not show Odoo has no bill.
            if existing_op.status != ErpSyncOperationStatus.UNCERTAIN:
                existing_op.status = ErpSyncOperationStatus.PENDING
                existing_op.last_error = None
                existing_op.finished_at = None
        return row, existing_op
    op = ErpSyncOperation(
        tenant_id=tenant_id,
        approval_id=row.id,
        supplier_invoice_id=inv.id,
        operation_type="create_draft_vendor_bill",
        idempotency_key=idempotency_key,
        status=ErpSyncOperationStatus.PENDING,
        payload={
            "supplier_invoice_id": str(inv.id),
            "purchase_order_id": str(inv.purchase_order_id) if inv.purchase_order_id else None,
            "invoice_number": inv.invoice_number,
            "document_id": str(inv.document_id) if inv.document_id else None,
        },
    )
    db.add(op)
    db.flush()
    return row, op


def reject_reconciliation(
    db: Session,
    *,
    tenant_id: UUID,
    approval_id: UUID,
    approver_user_id: UUID,
    approver_role: UserRole,
    note: str | None = None,
) -> ReconciliationApproval:
    if approver_role != UserRole.ADMIN:
        raise PermissionError("admin_approver_required")
    row = db.get(ReconciliationApproval, approval_id)
    if not row or row.tenant_id != tenant_id:
        raise ValueError("approval_not_found")
    if row.status != ApprovalStatus.PENDING:
        raise ValueError("approval_not_pending")
    if row.reviewer_user_id == approver_user_id:
        raise PermissionError("reviewer_approver_must_differ")
    row.status = ApprovalStatus.REJECTED
    row.approver_user_id = approver_user_id
    row.decided_at = datetime.now(UTC)
    row.note = note
    db.add(
        ApprovalAuditEvent(
            tenant_id=tenant_id,
            approval_id=row.id,
            actor_user_id=approver_user_id,
            action="rejected",
            details={"note": note},
        )
    )
    return row