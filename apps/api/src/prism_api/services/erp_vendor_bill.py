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
        raise RuntimeError("no_invoice_lines_for_odoo_create")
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


def _find_existing_draft(client: OdooClient, *, ref: str, partner_erp_id: str | None) -> int | None:
    domain = [["move_type", "=", "in_invoice"], ["state", "=", "draft"], ["ref", "=", ref]]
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


def create_or_get_draft_vendor_bill(db: Session, operation: ErpSyncOperation) -> ErpSyncOperation:
    approval = db.get(ReconciliationApproval, operation.approval_id)
    if not approval or approval.status != ApprovalStatus.APPROVED:
        raise PermissionError("approval_not_approved")
    if not operation.sync_authorized_at:
        raise PermissionError("sync_not_authorized")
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

    _ensure_odoo_messaging_prereqs()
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
    bill_id: int | None = _find_existing_draft(client, ref=prism_ref, partner_erp_id=partner_erp)

    if bill_id is None and po_erp_id:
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
            po_after = client.execute_kw(
                "purchase.order",
                "read",
                [[po_erp_id]],
                {"fields": ["invoice_ids"]},
                allow_write=False,
            )[0]
            new_ids = [int(i) for i in (po_after.get("invoice_ids") or []) if int(i) not in invoice_ids_before]
            if not new_ids:
                raise RuntimeError("no_new_vendor_bill_from_po_action")
            bill_id = int(new_ids[-1])
            client.execute_kw(
                "account.move",
                "write",
                [[bill_id], {"ref": prism_ref}],
                allow_write=True,
            )
        except Exception:  # noqa: BLE001
            bill_id = _create_draft_from_prism_lines(
                client,
                partner_id=partner_id,
                po_name=po_row["name"],
                prism_ref=prism_ref,
                inv=inv,
                db=db,
            )
            ext_chk = client.external_id("account.move", bill_id)
            if ext_chk and int(bill_id) in invoice_ids_before:
                raise RuntimeError("reused_existing_draft_instead_of_create")
    elif bill_id is None:
        raise RuntimeError("missing_po_link_for_odoo_bill")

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
    operation.finished_at = datetime.now(UTC)
    return operation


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
    op = db.get(ErpSyncOperation, operation_id)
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
    approval = db.get(ReconciliationApproval, op.approval_id)
    if not approval or approval.status != ApprovalStatus.APPROVED:
        raise PermissionError("approval_not_approved")
    if not op.sync_authorized_at and op.status != ErpSyncOperationStatus.UNCERTAIN:
        raise PermissionError("sync_not_authorized")
    op.status = ErpSyncOperationStatus.PROCESSING
    op.attempts += 1
    db.flush()
    try:
        return create_or_get_draft_vendor_bill(db, op)
    except PermissionError:
        raise
    except xmlrpc.client.Fault as exc:
        if op.erp_external_id:
            op.status = ErpSyncOperationStatus.UNCERTAIN
            op.last_error = repr(exc)
            op.finished_at = datetime.now(UTC)
        else:
            _schedule_retry(op, exc)
        raise
    except Exception as exc:  # noqa: BLE001
        if op.erp_external_id and "readback" in repr(exc):
            op.status = ErpSyncOperationStatus.UNCERTAIN
            op.last_error = repr(exc)
            op.finished_at = datetime.now(UTC)
        else:
            _schedule_retry(op, exc)
        raise