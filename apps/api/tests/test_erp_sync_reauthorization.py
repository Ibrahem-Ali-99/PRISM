"""A sync authorization covers one approval, and an operation never creates a second bill."""

from __future__ import annotations

import threading
import time
import uuid
import xmlrpc.client
from datetime import timedelta
from decimal import Decimal

import pytest
from fake_odoo import FakeOdoo
from sqlalchemy import select, text

from prism_api.db import SessionLocal
from prism_api.models import (
    ApprovalAuditEvent,
    ApprovalStatus,
    CatalogProduct,
    CatalogSupplier,
    ErpSyncOperation,
    ErpSyncOperationStatus,
    PurchaseOrder,
    PurchaseOrderLine,
    ReconciliationOutcome,
    ReconciliationRun,
    ReconciliationRunStatus,
    SupplierInvoice,
    SupplierInvoiceLine,
    Tenant,
    TolerancePolicy,
    User,
    UserRole,
)
from prism_api.security import hash_password
from prism_api.services import erp_vendor_bill
from prism_api.services.approval import (
    approve_reconciliation,
    invalidate_approvals_for_invoice,
    submit_for_approval,
)
from prism_api.services.erp_sync_authorization import authorize_erp_sync
from prism_api.services.erp_vendor_bill import process_sync_operation


@pytest.fixture
def odoo(monkeypatch):
    fake = FakeOdoo()
    monkeypatch.setattr(erp_vendor_bill, "OdooClient", fake)
    monkeypatch.setattr(erp_vendor_bill, "revalidate_before_erp_sync", lambda db, *, operation: None)
    return fake


@pytest.fixture
def ctx():
    db = SessionLocal()
    tenant = Tenant(name=f"T-{uuid.uuid4().hex[:8]}")
    db.add(tenant)
    db.flush()
    reviewer, admin = (
        User(
            tenant_id=tenant.id,
            email=f"{role.value}-{uuid.uuid4().hex}@example.com",
            full_name=role.value,
            role=role,
            password_hash=hash_password("x"),
        )
        for role in (UserRole.REVIEWER, UserRole.ADMIN)
    )
    supplier = CatalogSupplier(
        tenant_id=tenant.id, name="S", normalized_name="s", erp_external_id="odoo:res.partner:1"
    )
    db.add_all([reviewer, admin, supplier])
    db.flush()
    po = PurchaseOrder(
        tenant_id=tenant.id,
        supplier_id=supplier.id,
        name="PO1",
        currency="USD",
        erp_external_id=f"odoo:purchase.order:{uuid.uuid4().int % 10**9}",
    )
    policy = TolerancePolicy(tenant_id=tenant.id, version=1, is_active=True, name="p", config={})
    db.add_all([po, policy])
    db.flush()
    inv = SupplierInvoice(
        tenant_id=tenant.id,
        supplier_id=supplier.id,
        purchase_order_id=po.id,
        invoice_number="X",
        currency="USD",
        subtotal=Decimal(1),
        grand_total=Decimal(1),
    )
    product = CatalogProduct(tenant_id=tenant.id, name="P")
    db.add_all([inv, product])
    db.flush()
    pol = PurchaseOrderLine(
        tenant_id=tenant.id,
        purchase_order_id=po.id,
        product_id=product.id,
        ordered_qty=1,
        unit_price=1,
        erp_external_id=f"odoo:purchase.order.line:{uuid.uuid4().int % 10**9}",
    )
    db.add(pol)
    db.flush()
    db.add(
        SupplierInvoiceLine(
            tenant_id=tenant.id,
            supplier_invoice_id=inv.id,
            line_index=0,
            purchase_order_line_id=pol.id,
            quantity=1,
            unit_price=1,
            line_subtotal=1,
        )
    )
    db.commit()
    yield Flow(db, tenant.id, inv.id, policy.id, reviewer.id, admin.id)
    db.close()


class Flow:
    def __init__(self, db, tenant_id, invoice_id, policy_id, reviewer_id, admin_id) -> None:
        self.db = db
        self.tenant_id = tenant_id
        self.invoice_id = invoice_id
        self.policy_id = policy_id
        self.reviewer_id = reviewer_id
        self.admin_id = admin_id
        self.op_id = None

    def approve(self):
        run = ReconciliationRun(
            tenant_id=self.tenant_id,
            supplier_invoice_id=self.invoice_id,
            tolerance_policy_id=self.policy_id,
            status=ReconciliationRunStatus.SUCCEEDED,
            outcome=ReconciliationOutcome.PASSED,
            result_payload={},
        )
        self.db.add(run)
        self.db.commit()
        sub = submit_for_approval(
            self.db,
            tenant_id=self.tenant_id,
            reconciliation_run_id=run.id,
            reviewer_user_id=self.reviewer_id,
            reviewer_role=UserRole.REVIEWER,
        )
        self.db.commit()
        approval, op = approve_reconciliation(
            self.db,
            tenant_id=self.tenant_id,
            approval_id=sub.id,
            approver_user_id=self.admin_id,
            approver_role=UserRole.ADMIN,
        )
        self.db.commit()
        self.op_id = op.id
        return approval

    def authorize(self) -> None:
        authorize_erp_sync(
            self.db,
            tenant_id=self.tenant_id,
            operation_id=self.op_id,
            actor_user_id=self.admin_id,
            actor_role=UserRole.ADMIN,
        )
        self.db.commit()

    def revoke(self) -> None:
        invalidate_approvals_for_invoice(self.db, self.invoice_id, self.tenant_id)
        self.db.commit()

    def sync(self) -> ErpSyncOperation:
        """Mirror the worker: commit whether or not the sync succeeds."""
        try:
            return process_sync_operation(self.db, self.op_id, self.tenant_id)
        finally:
            self.db.commit()

    @property
    def op(self) -> ErpSyncOperation:
        return self.db.get(ErpSyncOperation, self.op_id, populate_existing=True)


def test_reapproval_requires_a_new_authorization(ctx, odoo):
    ctx.approve()
    ctx.authorize()
    ctx.revoke()
    ctx.approve()
    with pytest.raises(PermissionError, match="sync_not_authorized"):
        ctx.sync()
    assert odoo.bills == {}


class ConcurrentRevocation:
    """Revoke from a second session and wait until it finishes or blocks on a lock."""

    def __init__(self, ctx: Flow) -> None:
        self.thread = threading.Thread(target=self._revoke, args=(ctx.invoice_id, ctx.tenant_id), daemon=True)

    def _revoke(self, invoice_id, tenant_id) -> None:
        with SessionLocal() as db:
            invalidate_approvals_for_invoice(db, invoice_id, tenant_id)
            db.commit()

    def start(self) -> None:
        self.thread.start()
        waiting = text("select count(*) from pg_stat_activity where wait_event_type = 'Lock'")
        deadline = time.monotonic() + 10
        with SessionLocal() as db:
            while self.thread.is_alive() and not db.scalar(waiting):
                assert time.monotonic() < deadline, "revocation neither finished nor blocked"
                db.rollback()
                time.sleep(0.02)

    def join(self) -> None:
        self.thread.join(timeout=10)
        assert not self.thread.is_alive()


def _invalidations(ctx: Flow) -> list[ApprovalAuditEvent]:
    return list(
        ctx.db.scalars(
            select(ApprovalAuditEvent).where(
                ApprovalAuditEvent.tenant_id == ctx.tenant_id,
                ApprovalAuditEvent.action == "sync_authorization_invalidated",
            )
        )
    )


def test_approved_and_authorized_operation_creates_one_bill(ctx, odoo):
    ctx.approve()
    ctx.authorize()
    assert ctx.sync().status == ErpSyncOperationStatus.SUCCEEDED
    ctx.sync()
    assert [bill["ref"] for bill in odoo.bills.values()] == [f"PRISM-vendor_bill-{ctx.tenant_id}-{ctx.invoice_id}"]


def test_revoke_while_queued_sends_nothing_and_keeps_the_history(ctx, odoo):
    ctx.approve()
    ctx.authorize()
    ctx.revoke()
    with pytest.raises(PermissionError, match="approval_not_approved"):
        ctx.sync()
    assert odoo.bills == {}
    assert ctx.op.sync_authorized_at is None
    [event] = _invalidations(ctx)
    assert event.details["authorized_by_user_id"] == str(ctx.admin_id)


def test_revoke_during_processing_stops_the_write(ctx, odoo, monkeypatch):
    ctx.approve()
    ctx.authorize()
    revocation = ConcurrentRevocation(ctx)
    monkeypatch.setattr(erp_vendor_bill, "revalidate_before_erp_sync", lambda db, *, operation: revocation.start())
    with pytest.raises(PermissionError, match="approval_not_approved"):
        ctx.sync()
    revocation.join()
    assert odoo.bills == {}
    assert ctx.op.status == ErpSyncOperationStatus.PENDING
    assert ctx.op.sync_authorized_at is None


def test_revoke_during_the_write_waits_for_the_result(ctx, odoo):
    approval = ctx.approve()
    ctx.authorize()
    revocation = ConcurrentRevocation(ctx)
    odoo.hooks["account.move.create"] = revocation.start
    ctx.sync()
    revocation.join()
    assert len(odoo.bills) == 1
    assert ctx.op.status == ErpSyncOperationStatus.SUCCEEDED
    assert ctx.op.sync_authorized_at is not None
    ctx.db.refresh(approval)
    assert approval.status == ApprovalStatus.REVOKED


def test_failure_before_any_bill_call_is_retried(ctx, odoo):
    ctx.approve()
    ctx.authorize()
    odoo.failures["res.users.read"] = ConnectionError("down")
    with pytest.raises(ConnectionError):
        ctx.sync()
    assert ctx.op.status == ErpSyncOperationStatus.PENDING
    ctx.op.next_retry_at = None
    ctx.db.commit()
    assert ctx.sync().status == ErpSyncOperationStatus.SUCCEEDED
    assert len(odoo.bills) == 1


@pytest.mark.parametrize(
    "lost_call, error",
    [
        ("account.move.create", TimeoutError("reply lost")),
        ("account.move.create", KeyboardInterrupt()),
    ],
)
def test_write_with_unknown_outcome_is_never_repeated(ctx, odoo, lost_call, error):
    ctx.approve()
    ctx.authorize()
    odoo.failures[lost_call] = error  # Odoo never answers and shows no bill
    with pytest.raises(type(error)):
        process_sync_operation(ctx.db, ctx.op_id, ctx.tenant_id)
    if isinstance(error, KeyboardInterrupt):
        ctx.db.rollback()  # the worker died before committing anything further
    else:
        ctx.db.commit()
    assert ctx.op.status == ErpSyncOperationStatus.UNCERTAIN

    with pytest.raises(RuntimeError, match="uncertain_outcome"):
        ctx.sync()
    ctx.revoke()
    ctx.approve()
    ctx.authorize()
    assert ctx.op.status == ErpSyncOperationStatus.UNCERTAIN
    with pytest.raises(RuntimeError, match="uncertain_outcome"):
        ctx.sync()
    assert odoo.writes.count("account.move.create") == 1


def test_a_fault_after_odoo_saved_the_bill_does_not_create_a_second_one(ctx, odoo):
    ctx.approve()
    ctx.authorize()
    odoo.lost_replies["account.move.create"] = xmlrpc.client.Fault(1, "after commit")
    with pytest.raises(xmlrpc.client.Fault):
        ctx.sync()
    ctx.op.next_retry_at = None
    ctx.db.commit()
    assert ctx.sync().status == ErpSyncOperationStatus.SUCCEEDED
    assert len(odoo.bills) == 1


def test_uncertain_operation_adopts_the_bill_found_in_odoo(ctx, odoo):
    ctx.approve()
    ctx.authorize()
    odoo.lost_replies["account.move.create"] = TimeoutError("reply lost")
    with pytest.raises(TimeoutError):
        ctx.sync()
    op = ctx.sync()
    assert op.status == ErpSyncOperationStatus.SUCCEEDED
    assert op.erp_external_id == "odoo:account.move:1"
    assert len(odoo.bills) == 1


def test_reapproval_after_success_changes_nothing(ctx, odoo):
    ctx.approve()
    ctx.authorize()
    ctx.sync()
    authorized_at, approval_id = ctx.op.sync_authorized_at, ctx.op.approval_id
    ctx.revoke()
    ctx.approve()
    ctx.authorize()
    assert ctx.sync().status == ErpSyncOperationStatus.SUCCEEDED
    assert (ctx.op.sync_authorized_at, ctx.op.approval_id) == (authorized_at, approval_id)
    assert len(odoo.bills) == 1


def test_authorization_older_than_the_approval_is_refused(ctx, odoo):
    """Rows left behind by the old behaviour."""
    approval = ctx.approve()
    ctx.authorize()
    ctx.op.sync_authorized_at = approval.decided_at - timedelta(seconds=1)
    ctx.db.commit()
    with pytest.raises(PermissionError, match="sync_not_authorized"):
        ctx.sync()
    assert odoo.bills == {}
