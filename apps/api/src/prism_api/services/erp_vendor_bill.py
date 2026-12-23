"""Create or retrieve draft vendor bills in Odoo — never post or pay."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID

import xmlrpc.client

from sqlalchemy import select
from sqlalchemy.orm import Session

from prism_api.models import (
    ApprovalStatus,
    CatalogSupplier,
    ErpSyncOperation,
    ErpSyncOperationStatus,
    PurchaseOrder,
    PurchaseOrderLine,
    ReconciliationApproval,
    SupplierInvoice,
    SupplierInvoiceLine,
)
from prism_api.services.erp_sync_authorization import lock_operation
from prism_api.services.erp_sync_guard import revalidate_before_erp_sync
from prism_api.services.odoo_client import OdooClient


def _ensure_odoo_messaging_prereqs() -> None:
    admin = OdooClient.from_settings(integration=False)
    admin.connect()
    admin.execute_kw("res.company", "write", [[1], {"email": "prism@localhost"}], allow_write=True)
    admin.execute_kw("res.partner", "write", [[1], {"email": "prism@localhost"}], allow_write=True)
    for login in ("admin", "prism_integration"):
        ids = admin.execute_kw("res.users", "search", [[["login", "=", login]]], allow_write=False)
        if ids:
            admin.execute_kw(
                "res.users",
                "write",
                [[ids[0]], {"email": f"{login}@localhost"}],
                allow_write=True,
            )


class NoInvoiceLines(RuntimeError):
    """Raised before any Odoo call, so nothing was written."""


def _prism_sync_ref(operation: ErpSyncOperation) -> str:
    return f"PRISM-{operation.idempotency_key.replace(':', '-')}"


def _readback_draft_bill(client: OdooClient, bill_id: int) -> dict:
    rows = client.search_read(
        "account.move",
        [["id", "=", bill_id]],
        [
            "id",
            "state",
            "move_type",
            "name",
            "ref",
            "partner_id",
            "invoice_origin",
            "amount_untaxed",
            "amount_total",
            "currency_id",
            "invoice_line_ids",
        ],
        limit=1,
    )
    if not rows:
        raise RuntimeError("odoo_readback_missing")
    bill = rows[0]
    if bill.get("move_type") != "in_invoice":
        raise RuntimeError("odoo_readback_wrong_move_type")
    if bill.get("state") != "draft":
        raise RuntimeError(f"odoo_readback_not_draft:{bill.get('state')}")
    line_ids = bill.get("invoice_line_ids") or []
    lines = []
    if line_ids:
        lines = client.execute_kw(
            "account.move.line",
            "read",
            [line_ids],
            {"fields": ["name", "quantity", "price_unit", "price_subtotal", "purchase_line_id"]},
            allow_write=False,
        )
    bill["lines"] = lines
    return bill


def _create_draft_from_prism_lines(
    client: OdooClient,
    *,
    partner_id: int,
    po_name: str,
    prism_ref: str,
    inv: SupplierInvoice,
    db: Session,
) -> int:
    lines_db = db.scalars(
        select(SupplierInvoiceLine)
        .where(SupplierInvoiceLine.supplier_invoice_id == inv.id)
        .order_by(SupplierInvoiceLine.line_index)
    ).all()
    invoice_lines = []
    for ln in lines_db:
        if not ln.purchase_order_line_id:
            continue
        pol = db.get(PurchaseOrderLine, ln.purchase_order_line_id)
        if not pol or not pol.erp_external_id:
            continue
        odoo_pol_id = int(pol.erp_external_id.split(":")[-1])
        invoice_lines.append(
            (
                0,
                0,
                {
                    "name": ln.description or f"Line {ln.line_index}",
                    "quantity": float(ln.quantity),
                    "price_unit": float(ln.unit_price),
                    "purchase_line_id": odoo_pol_id,
                },
            )
        )
    if not invoice_lines:
        raise NoInvoiceLines("no_invoice_lines_for_odoo_create")
    return int(
        client.execute_kw(
            "account.move",
            "create",
            [
                {
                    "move_type": "in_invoice",
                    "partner_id": partner_id,
                    "ref": prism_ref,
                    "invoice_origin": po_name,
                    "invoice_line_ids": invoice_lines,
                }
            ],
            allow_write=True,
        )
    )


def _find_existing_bill(client: OdooClient, *, ref: str, partner_erp_id: str | None) -> int | None:
    # Any state: a bill already posted or cancelled under this reference must not be replaced.
    domain = [["move_type", "=", "in_invoice"], ["ref", "=", ref]]
    if partner_erp_id:
        try:
            partner_id = int(partner_erp_id.split(":")[-1])
            domain.append(["partner_id", "=", partner_id])
        except ValueError:
            pass
    ids = client.execute_kw("account.move", "search", [domain], {"limit": 2}, allow_write=False)
    if not ids:
        return None
    if len(ids) > 1:
        raise RuntimeError("odoo_duplicate_draft_candidates")
    return int(ids[0])


def _require_authorization(approval: ReconciliationApproval | None, operation: ErpSyncOperation) -> None:
    if not approval or approval.status != ApprovalStatus.APPROVED:
        raise PermissionError("approval_not_approved")
    authorized_at = operation.sync_authorized_at
    # An authorization older than the approval belongs to an earlier, revoked one.
    if not authorized_at or (approval.decided_at and authorized_at < approval.decided_at):
        raise PermissionError("sync_not_authorized")


def _claim_for_write(db: Session, operation: ErpSyncOperation) -> None:
    """Commit "Odoo may be written" first, then recheck under lock until the result is committed.

    If the process dies during the write, the operation is left uncertain and is never re-created.
    Revocation waits for these locks, so it lands either before the recheck or after the write.
    """
    operation.status = ErpSyncOperationStatus.UNCERTAIN
    db.commit()
    approval = db.get(
        ReconciliationApproval, operation.approval_id, with_for_update={"read": True}, populate_existing=True
    )
    lock_operation(db, operation.id)
    try:
        if not approval or approval.id != operation.approval_id:
            raise PermissionError("approval_not_approved")
        _require_authorization(approval, operation)
    except PermissionError:
        operation.status = ErpSyncOperationStatus.PENDING  # nothing was written
        raise


def _create_draft_bill(
    client: OdooClient,
    *,
    po_erp_id: int,
    prism_ref: str,
    inv: SupplierInvoice,
    db: Session,
    operation: ErpSyncOperation,
) -> int:
    po_row = client.execute_kw(
        "purchase.order",
        "read",
        [[po_erp_id]],
        {"fields": ["invoice_ids", "name", "partner_id"]},
        allow_write=False,
    )[0]
    invoice_ids_before = {int(i) for i in (po_row.get("invoice_ids") or [])}
    partner_id = int((po_row.get("partner_id") or [0])[0])
    try:
        client.execute_kw(
            "purchase.order",
            "action_create_invoice",
            [[po_erp_id]],
            {},
            allow_write=True,
        )
    except xmlrpc.client.Fault:
        pass  # Odoo can fault after committing, so the read below decides whether a bill exists.
    po_after = client.execute_kw(
        "purchase.order",
        "read",
        [[po_erp_id]],
        {"fields": ["invoice_ids"]},
        allow_write=False,
    )[0]
    new_ids = [int(i) for i in (po_after.get("invoice_ids") or []) if int(i) not in invoice_ids_before]
    if new_ids:
        bill_id = new_ids[-1]
        client.execute_kw("account.move", "write", [[bill_id], {"ref": prism_ref}], allow_write=True)
        return bill_id
    try:
        bill_id = _create_draft_from_prism_lines(
            client,
            partner_id=partner_id,
            po_name=po_row["name"],
            prism_ref=prism_ref,
            inv=inv,
            db=db,
        )
    except (xmlrpc.client.Fault, NoInvoiceLines):
        operation.status = ErpSyncOperationStatus.PROCESSING  # Odoo rejected it: safe to retry
        raise
    if bill_id in invoice_ids_before:
        raise RuntimeError("reused_existing_draft_instead_of_create")
    return bill_id


def _record_success(
    db: Session, operation: ErpSyncOperation, inv: SupplierInvoice, client: OdooClient, bill_id: int
) -> ErpSyncOperation:
    ext = client.external_id("account.move", bill_id)
    conflict = db.scalar(
        select(SupplierInvoice.id).where(
            SupplierInvoice.tenant_id == operation.tenant_id,
            SupplierInvoice.erp_external_id == ext,
            SupplierInvoice.id != inv.id,
        )
    )
    if conflict:
        raise RuntimeError(f"erp_external_id_already_linked:{ext}")
    readback = _readback_draft_bill(client, bill_id)

    inv.erp_external_id = ext
    operation.erp_external_id = ext
    operation.readback_payload = readback
    operation.status = ErpSyncOperationStatus.SUCCEEDED
    operation.last_error = None
    operation.finished_at = datetime.now(UTC)
    return operation


def _reconcile_uncertain(db: Session, operation: ErpSyncOperation) -> ErpSyncOperation:
    """Look for the bill an earlier attempt may have created. Never writes to Odoo."""
    inv = db.get(SupplierInvoice, operation.supplier_invoice_id)
    if not inv or inv.tenant_id != operation.tenant_id:
        raise ValueError("invoice_not_found")
    client = OdooClient.from_settings(integration=True)
    client.connect()
    supplier = db.get(CatalogSupplier, inv.supplier_id)
    if inv.erp_external_id:
        bill_id = int(inv.erp_external_id.split(":")[-1])
    else:
        bill_id = _find_existing_bill(
            client,
            ref=_prism_sync_ref(operation),
            partner_erp_id=supplier.erp_external_id if supplier else None,
        )
    if bill_id is None:
        raise RuntimeError("uncertain_outcome_check_odoo_manually")
    return _record_success(db, operation, inv, client, bill_id)


def create_or_get_draft_vendor_bill(db: Session, operation: ErpSyncOperation) -> ErpSyncOperation:
    approval = db.get(ReconciliationApproval, operation.approval_id)
    _require_authorization(approval, operation)
    revalidate_before_erp_sync(db, operation=operation)
    inv = db.get(SupplierInvoice, operation.supplier_invoice_id)
    if not inv or inv.tenant_id != operation.tenant_id:
        raise ValueError("invoice_not_found")

    if inv.erp_external_id:
        client = OdooClient.from_settings(integration=True)
        bill_id = int(inv.erp_external_id.split(":")[-1])
        readback = _readback_draft_bill(client, bill_id)
        operation.erp_external_id = inv.erp_external_id
        operation.readback_payload = readback
        operation.status = ErpSyncOperationStatus.SUCCEEDED
        operation.finished_at = datetime.now(UTC)
        return operation

    client = OdooClient.from_settings(integration=True)
    client.connect()
    supplier = db.get(CatalogSupplier, inv.supplier_id)
    partner_erp = supplier.erp_external_id if supplier else None
    po_erp_id = None
    if inv.purchase_order_id:
        po = db.get(PurchaseOrder, inv.purchase_order_id)
        if po and po.tenant_id == operation.tenant_id:
            po_erp_id = int(po.erp_external_id.split(":")[-1])

    prism_ref = _prism_sync_ref(operation)
    bill_id = _find_existing_bill(client, ref=prism_ref, partner_erp_id=partner_erp)
    if bill_id is None:
        if not po_erp_id:
            raise RuntimeError("missing_po_link_for_odoo_bill")
        _claim_for_write(db, operation)
        try:
            _ensure_odoo_messaging_prereqs()
        except Exception:
            operation.status = ErpSyncOperationStatus.PROCESSING  # no bill call made yet
            raise
        bill_id = _create_draft_bill(
            client, po_erp_id=po_erp_id, prism_ref=prism_ref, inv=inv, db=db, operation=operation
        )
    return _record_success(db, operation, inv, client, bill_id)


def _schedule_retry(op: ErpSyncOperation, exc: BaseException) -> None:
    op.last_error = repr(exc)
    if op.attempts >= 5:
        op.status = ErpSyncOperationStatus.FAILED
        op.finished_at = datetime.now(UTC)
        op.next_retry_at = None
        return
    delay_sec = min(300, 2 ** op.attempts)
    op.status = ErpSyncOperationStatus.PENDING
    op.next_retry_at = datetime.now(UTC) + timedelta(seconds=delay_sec)
    op.finished_at = None


def process_sync_operation(db: Session, operation_id: UUID, tenant_id: UUID) -> ErpSyncOperation:
    op = lock_operation(db, operation_id)
    if not op or op.tenant_id != tenant_id:
        raise ValueError("operation_not_found")
    if op.status == ErpSyncOperationStatus.SUCCEEDED and op.erp_external_id:
        return op
    now = datetime.now(UTC)
    if op.status == ErpSyncOperationStatus.PROCESSING:
        stale_after = timedelta(minutes=5)
        if op.updated_at:
            updated = op.updated_at if op.updated_at.tzinfo else op.updated_at.replace(tzinfo=UTC)
            if now - updated < stale_after:
                return op
        op.status = ErpSyncOperationStatus.PENDING
    if op.next_retry_at and op.next_retry_at > now and op.status == ErpSyncOperationStatus.PENDING:
        return op
    approval = db.get(ReconciliationApproval, op.approval_id, populate_existing=True)
    if op.status == ErpSyncOperationStatus.UNCERTAIN:
        if not approval or approval.status != ApprovalStatus.APPROVED:
            raise PermissionError("approval_not_approved")
        op.attempts += 1
        try:
            return _reconcile_uncertain(db, op)
        except Exception as exc:  # noqa: BLE001
            op.last_error = repr(exc)
            raise
    _require_authorization(approval, op)
    op.status = ErpSyncOperationStatus.PROCESSING
    op.attempts += 1
    db.flush()
    try:
        return create_or_get_draft_vendor_bill(db, op)
    except Exception as exc:  # noqa: BLE001
        if op.status == ErpSyncOperationStatus.UNCERTAIN:  # the write may have reached Odoo
            op.last_error = repr(exc)
            op.finished_at = datetime.now(UTC)
        elif isinstance(exc, PermissionError):
            op.status = ErpSyncOperationStatus.PENDING
        else:
            _schedule_retry(op, exc)
        raise
