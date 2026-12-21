"""Phase 4 approval and outbox idempotency."""

from __future__ import annotations

import uuid
from decimal import Decimal

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from prism_api.db import SessionLocal
from prism_api.models import (
    ApprovalStatus,
    CatalogSupplier,
    ErpSyncOperation,
    ErpSyncOperationStatus,
    ReconciliationOutcome,
    ReconciliationRun,
    ReconciliationRunStatus,
    SupplierInvoice,
    Tenant,
    TolerancePolicy,
    User,
    UserRole,
)
from prism_api.security import hash_password
from prism_api.services.approval import approve_reconciliation, submit_for_approval


def _users():
    db = SessionLocal()
    tenant = Tenant(name=f"T-{uuid.uuid4().hex[:8]}")
    db.add(tenant)
    db.flush()
    reviewer = User(
        tenant_id=tenant.id,
        email=f"rev-{uuid.uuid4().hex}@example.com",
        full_name="Reviewer",
        role=UserRole.REVIEWER,
        password_hash=hash_password("x"),
    )
    admin = User(
        tenant_id=tenant.id,
        email=f"adm-{uuid.uuid4().hex}@example.com",
        full_name="Admin",
        role=UserRole.ADMIN,
        password_hash=hash_password("x"),
    )
    supplier = CatalogSupplier(
        tenant_id=tenant.id,
        name="Sup",
        normalized_name="sup",
        erp_external_id="odoo:res.partner:1",
    )
    db.add_all([reviewer, admin, supplier])
    db.flush()
    policy = TolerancePolicy(
        tenant_id=tenant.id,
        version=1,
        is_active=True,
        name="t",
        config={},
    )
    inv = SupplierInvoice(
        tenant_id=tenant.id,
        supplier_id=supplier.id,
        invoice_number="INV-T",
        currency="USD",
        subtotal=Decimal("10"),
        grand_total=Decimal("10"),
    )
    db.add_all([policy, inv])
    db.flush()
    run = ReconciliationRun(
        tenant_id=tenant.id,
        supplier_invoice_id=inv.id,
        tolerance_policy_id=policy.id,
        status=ReconciliationRunStatus.SUCCEEDED,
        outcome=ReconciliationOutcome.PASSED,
        result_payload={"outcome": "passed"},
    )
    db.add(run)
    db.commit()
    ctx = {
        "db": db,
        "tenant_id": tenant.id,
        "run_id": run.id,
        "inv_id": inv.id,
        "reviewer_id": reviewer.id,
        "admin_id": admin.id,
    }
    yield ctx
    db.close()


@pytest.fixture
def ctx():
    yield from _users()


def test_reviewer_cannot_approve(ctx):
    db = ctx["db"]
    sub = submit_for_approval(
        db,
        tenant_id=ctx["tenant_id"],
        reconciliation_run_id=ctx["run_id"],
        reviewer_user_id=ctx["reviewer_id"],
        reviewer_role=UserRole.REVIEWER,
    )
    db.commit()
    with pytest.raises(PermissionError):
        approve_reconciliation(
            db,
            tenant_id=ctx["tenant_id"],
            approval_id=sub.id,
            approver_user_id=ctx["reviewer_id"],
            approver_role=UserRole.REVIEWER,
        )


def test_single_outbox_row(ctx):
    db = ctx["db"]
    sub = submit_for_approval(
        db,
        tenant_id=ctx["tenant_id"],
        reconciliation_run_id=ctx["run_id"],
        reviewer_user_id=ctx["reviewer_id"],
        reviewer_role=UserRole.REVIEWER,
    )
    db.commit()
    approval, _op = approve_reconciliation(
        db,
        tenant_id=ctx["tenant_id"],
        approval_id=sub.id,
        approver_user_id=ctx["admin_id"],
        approver_role=UserRole.ADMIN,
    )
    db.commit()
    assert approval.status == ApprovalStatus.APPROVED
    n = db.scalar(
        select(func.count())
        .select_from(ErpSyncOperation)
        .where(ErpSyncOperation.tenant_id == ctx["tenant_id"])
    )
    assert n == 1


def test_duplicate_idempotency_key(ctx):
    db = ctx["db"]
    sub = submit_for_approval(
        db,
        tenant_id=ctx["tenant_id"],
        reconciliation_run_id=ctx["run_id"],
        reviewer_user_id=ctx["reviewer_id"],
        reviewer_role=UserRole.REVIEWER,
    )
    db.commit()
    _, op = approve_reconciliation(
        db,
        tenant_id=ctx["tenant_id"],
        approval_id=sub.id,
        approver_user_id=ctx["admin_id"],
        approver_role=UserRole.ADMIN,
    )
    db.commit()
    db.add(
        ErpSyncOperation(
            tenant_id=ctx["tenant_id"],
            approval_id=sub.id,
            supplier_invoice_id=ctx["inv_id"],
            operation_type="create_draft_vendor_bill",
            idempotency_key=op.idempotency_key,
            status=ErpSyncOperationStatus.PENDING,
            payload=op.payload,
        )
    )
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()