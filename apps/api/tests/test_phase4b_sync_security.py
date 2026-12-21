"""Phase 4B — sync authorization and tenant isolation."""

from __future__ import annotations

import uuid
from decimal import Decimal

import pytest

from prism_api.db import SessionLocal
from prism_api.models import (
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
from prism_api.services.erp_sync_authorization import authorize_erp_sync
from prism_api.services.erp_vendor_bill import process_sync_operation


def _ctx():
    db = SessionLocal()
    tenant = Tenant(name=f"T-{uuid.uuid4().hex[:8]}")
    other = Tenant(name=f"T-{uuid.uuid4().hex[:8]}")
    db.add_all([tenant, other])
    db.flush()
    reviewer = User(
        tenant_id=tenant.id,
        email=f"rev-{uuid.uuid4().hex}@x.com",
        full_name="R",
        role=UserRole.REVIEWER,
        password_hash=hash_password("x"),
    )
    admin = User(
        tenant_id=tenant.id,
        email=f"adm-{uuid.uuid4().hex}@x.com",
        full_name="A",
        role=UserRole.ADMIN,
        password_hash=hash_password("x"),
    )
    intruder = User(
        tenant_id=other.id,
        email=f"int-{uuid.uuid4().hex}@x.com",
        full_name="I",
        role=UserRole.ADMIN,
        password_hash=hash_password("x"),
    )
    db.add_all([reviewer, admin, intruder])
    db.flush()
    supplier = CatalogSupplier(
        tenant_id=tenant.id,
        name="S",
        normalized_name="s",
        erp_external_id="odoo:res.partner:1",
    )
    db.add(supplier)
    db.flush()
    policy = TolerancePolicy(tenant_id=tenant.id, version=1, is_active=True, name="p", config={})
    inv = SupplierInvoice(
        tenant_id=tenant.id,
        supplier_id=supplier.id,
        invoice_number="X",
        currency="USD",
        subtotal=Decimal("1"),
        grand_total=Decimal("1"),
    )
    db.add_all([policy, inv])
    db.flush()
    run = ReconciliationRun(
        tenant_id=tenant.id,
        supplier_invoice_id=inv.id,
        tolerance_policy_id=policy.id,
        status=ReconciliationRunStatus.SUCCEEDED,
        outcome=ReconciliationOutcome.PASSED,
        result_payload={},
    )
    db.add(run)
    db.commit()
    yield {
        "db": db,
        "tenant_id": tenant.id,
        "other_tenant": other.id,
        "run_id": run.id,
        "reviewer_id": reviewer.id,
        "admin_id": admin.id,
        "intruder_id": intruder.id,
    }
    db.close()


@pytest.fixture
def ctx():
    yield from _ctx()


def test_sync_blocked_without_authorization(ctx):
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
    with pytest.raises(PermissionError, match="sync_not_authorized"):
        process_sync_operation(db, op.id, ctx["tenant_id"])


def test_cross_tenant_sync_denied(ctx):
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
    authorize_erp_sync(
        db,
        tenant_id=ctx["tenant_id"],
        operation_id=op.id,
        actor_user_id=ctx["admin_id"],
        actor_role=UserRole.ADMIN,
    )
    db.commit()
    with pytest.raises(ValueError, match="operation_not_found"):
        process_sync_operation(db, op.id, ctx["other_tenant"])


def test_reviewer_cannot_authorize_sync(ctx):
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
    with pytest.raises(PermissionError):
        authorize_erp_sync(
            db,
            tenant_id=ctx["tenant_id"],
            operation_id=op.id,
            actor_user_id=ctx["reviewer_id"],
            actor_role=UserRole.REVIEWER,
        )