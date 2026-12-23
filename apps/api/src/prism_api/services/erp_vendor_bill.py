"""Create or retrieve draft vendor bills in Odoo — never post or pay."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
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
from prism_api.services.approval import require_invoice_unchanged
from prism_api.services.erp_sync_authorization import lock_operation
from prism_api.services.erp_sync_guard import revalidate_before_erp_sync
from prism_api.services.odoo_client import OdooClient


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
            "amount_tax",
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
            {"fields": ["name", "quantity", "price_unit", "price_subtotal", "purchase_line_id", "tax_ids"]},
            allow_write=False,
        )
    bill["lines"] = lines
    return bill


class BillNotBuildable(RuntimeError):
    """The approved invoice cannot be reproduced as a bill. Raised before any write."""


def _money(value: object, places: int) -> Decimal:
    return Decimal(str(value)).quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)


def _currency(client: OdooClient, code: str) -> tuple[int, int]:
    rows = client.search_read("res.currency", [["name", "=", code]], ["id", "decimal_places"], limit=1)
    if not rows:
        raise BillNotBuildable(f"invoice_currency_not_active_in_odoo: {code}")
    return int(rows[0]["id"]), int(rows[0]["decimal_places"])


def _invoice_lines(db: Session, inv: SupplierInvoice) -> list[tuple[SupplierInvoiceLine, int]]:
    """Each approved line with the Odoo id of its purchase order line."""
    lines = db.scalars(
        select(SupplierInvoiceLine)
        .where(SupplierInvoiceLine.supplier_invoice_id == inv.id)
        .order_by(SupplierInvoiceLine.line_index)
    ).all()
    if not lines:
        raise BillNotBuildable("invoice_has_no_lines")
    linked = []
    for line in lines:
        pol = db.get(PurchaseOrderLine, line.purchase_order_line_id) if line.purchase_order_line_id else None
        if not pol or pol.purchase_order_id != inv.purchase_order_id:
            raise BillNotBuildable(f"invoice_line_not_linked_to_order_line: line {line.line_index + 1}")
        linked.append((line, int(pol.erp_external_id.split(":")[-1])))
    return linked


def _require_exact_amounts(inv: SupplierInvoice, lines: list[SupplierInvoiceLine], places: int) -> None:
    """Odoo computes amounts from quantity and price, so the invoice has to add up to the cent."""
    problems = [
        f"line {ln.line_index + 1}: quantity x unit price is not its total"
        for ln in lines
        if _money(Decimal(str(ln.quantity)) * Decimal(str(ln.unit_price)), places) != _money(ln.line_subtotal, places)
    ]
    if sum((_money(ln.line_subtotal, places) for ln in lines), Decimal(0)) != _money(inv.subtotal, places):
        problems.append("lines do not add up to the untaxed amount")
    if _money(inv.freight_total, places):
        problems.append("freight is not a purchase order line")
    if _money(inv.subtotal, places) + _money(inv.tax_total, places) != _money(inv.grand_total, places):
        problems.append("untaxed amount plus tax is not the total")
    if problems:
        raise BillNotBuildable(f"invoice_cannot_be_billed_exactly: {'; '.join(problems)}")


def _taxes(
    client: OdooClient, inv: SupplierInvoice, lines: list[SupplierInvoiceLine], order_taxes: list[list[int]], places: int
) -> tuple[list[list[int]], dict | None]:
    """The order lines' taxes, only if they give exactly the tax on the invoice. Never Odoo's defaults.

    Odoo may round tax on each line where the supplier rounded it once on the subtotal. Then the
    second value corrects this one bill's tax, as editing the tax amount on a bill does in Odoo.
    """
    expected = _money(inv.tax_total, places)
    if not expected:
        return [[] for _ in lines], None
    wanted = sorted({tax_id for taxes in order_taxes for tax_id in taxes})
    taxes = {}
    if wanted:
        fields = ["amount", "amount_type", "price_include", "include_base_amount", "tax_group_id"]
        rows = client.execute_kw("account.tax", "read", [wanted], {"fields": fields}, allow_write=False)
        taxes = {int(row["id"]): row for row in rows}
    if any(t["amount_type"] != "percent" or t["price_include"] or t["include_base_amount"] for t in taxes.values()):
        raise BillNotBuildable("invoice_tax_cannot_be_mapped: only tax-excluded percentage taxes are supported")
    company = client.execute_kw(
        "res.company", "search_read", [[]], {"fields": ["tax_calculation_rounding_method"], "limit": 1}
    )
    per_line = company[0]["tax_calculation_rounding_method"] == "round_per_line"
    once: dict[int, Decimal] = {}
    each_line: dict[int, Decimal] = {}
    for line, line_taxes in zip(lines, order_taxes, strict=True):
        for tax_id in line_taxes:
            amount = _money(line.line_subtotal, places) * Decimal(str(taxes[tax_id]["amount"])) / 100
            once[tax_id] = once.get(tax_id, Decimal(0)) + amount
            each_line[tax_id] = each_line.get(tax_id, Decimal(0)) + _money(amount, places)
    rounded_once = sum((_money(amount, places) for amount in once.values()), Decimal(0))
    computed = sum(each_line.values(), Decimal(0)) if per_line else rounded_once
    if computed == expected:
        return order_taxes, None
    # One tax only: with several, Odoo would put the whole difference on one of them.
    if len(once) == 1 and rounded_once == expected:
        group_id = int(taxes[next(iter(once))]["tax_group_id"][0])
        group = {"id": group_id, "tax_amount_currency": float(expected)}
        return order_taxes, {"subtotals": [{"tax_groups": [group]}]}
    raise BillNotBuildable(
        f"invoice_tax_cannot_be_mapped: the taxes on the purchase order lines give {computed}, "
        f"the invoice says {expected}; correct the order's taxes in Odoo and retry"
    )


def _bill_values(
    client: OdooClient,
    db: Session,
    inv: SupplierInvoice,
    *,
    po_erp_id: int,
    partner_erp_id: str | None,
    prism_ref: str,
) -> dict:
    """The draft bill for exactly the approved invoice. Reads only."""
    linked = _invoice_lines(db, inv)
    lines = [line for line, _ in linked]
    currency_id, places = _currency(client, inv.currency)
    _require_exact_amounts(inv, lines, places)
    order = client.execute_kw(
        "purchase.order", "read", [[po_erp_id]], {"fields": ["name", "partner_id"]}, allow_write=False
    )[0]
    partner_id = int(order["partner_id"][0])
    if partner_erp_id and partner_id != int(partner_erp_id.split(":")[-1]):
        raise BillNotBuildable("purchase_order_supplier_differs_from_invoice_supplier")
    rows = client.execute_kw(
        "purchase.order.line",
        "read",
        [sorted({pol_id for _, pol_id in linked})],
        {"fields": ["product_id", "product_uom", "taxes_id"]},
        allow_write=False,
    )
    order_lines = {int(row["id"]): row for row in rows}
    missing = [pol_id for _, pol_id in linked if pol_id not in order_lines]
    if missing:
        raise BillNotBuildable(f"odoo_purchase_order_line_missing: {missing}")
    taxes, tax_correction = _taxes(
        client, inv, lines, [list(order_lines[pol_id]["taxes_id"]) for _, pol_id in linked], places
    )
    return {
        **({"tax_totals": tax_correction} if tax_correction else {}),
        "move_type": "in_invoice",
        "partner_id": partner_id,
        "currency_id": currency_id,
        "ref": prism_ref,
        "invoice_origin": order["name"],
        "invoice_line_ids": [
            (
                0,
                0,
                {
                    "name": line.description or f"Line {line.line_index + 1}",
                    "product_id": order_lines[pol_id]["product_id"][0],
                    "product_uom_id": order_lines[pol_id]["product_uom"][0],
                    "quantity": float(line.quantity),
                    "price_unit": float(line.unit_price),
                    "discount": 0.0,
                    "tax_ids": [(6, 0, line_taxes)],
                    "purchase_line_id": pol_id,
                },
            )
            for (line, pol_id), line_taxes in zip(linked, taxes, strict=True)
        ],
    }


def _bill_mismatches(client: OdooClient, db: Session, inv: SupplierInvoice, bill: dict) -> list[str]:
    """How the bill Odoo holds differs from the approved invoice."""
    _, places = _currency(client, inv.currency)
    found = []
    if bill["currency_id"][1] != inv.currency:
        found.append(f"currency {bill['currency_id'][1]} instead of {inv.currency}")
    supplier = db.get(CatalogSupplier, inv.supplier_id)
    if supplier and supplier.erp_external_id and bill["partner_id"][0] != int(supplier.erp_external_id.split(":")[-1]):
        found.append("supplier differs")
    for label, actual, approved in (
        ("untaxed amount", bill["amount_untaxed"], inv.subtotal),
        ("tax", bill["amount_tax"], inv.tax_total),
        ("total", bill["amount_total"], inv.grand_total),
    ):
        if _money(actual, places) != _money(approved, places):
            found.append(f"{label} {_money(actual, places)} instead of {_money(approved, places)}")
    actual_lines = sorted(
        (
            (line["purchase_line_id"] or [0])[0],
            Decimal(str(line["quantity"])),
            Decimal(str(line["price_unit"])),
            _money(line["price_subtotal"], places),
        )
        for line in bill["lines"]
    )
    approved_lines = sorted(
        (pol_id, Decimal(str(line.quantity)), Decimal(str(line.unit_price)), _money(line.line_subtotal, places))
        for line, pol_id in _invoice_lines(db, inv)
    )
    if actual_lines != approved_lines:
        found.append("lines differ")
    return found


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


def _require_sender_email(client: OdooClient) -> None:
    """Odoo refuses to post the bill's note from a user without an email address."""
    rows = client.execute_kw("res.users", "read", [[client.uid]], {"fields": ["email"]})
    if not rows or not rows[0].get("email"):
        raise RuntimeError(
            f"odoo_integration_user_has_no_email: set an email on the Odoo user "
            f"'{client.username}' and retry; no bill was created"
        )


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
        inv = db.get(SupplierInvoice, operation.supplier_invoice_id, populate_existing=True)
        require_invoice_unchanged(db, approval, inv)
    except PermissionError:
        operation.status = ErpSyncOperationStatus.PENDING  # nothing was written
        raise


def _create_bill(client: OdooClient, values: dict, operation: ErpSyncOperation) -> int:
    try:
        return int(client.execute_kw("account.move", "create", [values], allow_write=True))
    except xmlrpc.client.Fault:
        # Odoo rejected it, or faulted after saving; the retry looks up the reference before creating.
        operation.status = ErpSyncOperationStatus.PROCESSING
        raise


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
    mismatches = _bill_mismatches(client, db, inv, readback)

    inv.erp_external_id = ext
    operation.erp_external_id = ext
    operation.readback_payload = readback
    operation.finished_at = datetime.now(UTC)
    if mismatches:
        # A person has to look at it: the bill exists, so it is never created again.
        operation.status = ErpSyncOperationStatus.UNCERTAIN
        operation.last_error = f"bill_does_not_match_invoice: {'; '.join(mismatches)}"
    else:
        operation.status = ErpSyncOperationStatus.SUCCEEDED
        operation.last_error = None
    return operation


def _reconcile_uncertain(db: Session, operation: ErpSyncOperation) -> ErpSyncOperation:
    """Look for the bill an earlier attempt may have created. Never writes to Odoo."""
    inv = db.get(SupplierInvoice, operation.supplier_invoice_id)
    if not inv or inv.tenant_id != operation.tenant_id:
        raise ValueError("invoice_not_found")
    require_invoice_unchanged(db, db.get(ReconciliationApproval, operation.approval_id), inv)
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
    inv = db.get(SupplierInvoice, operation.supplier_invoice_id)
    if not inv or inv.tenant_id != operation.tenant_id:
        raise ValueError("invoice_not_found")
    require_invoice_unchanged(db, approval, inv)
    revalidate_before_erp_sync(db, operation=operation)

    client = OdooClient.from_settings(integration=True)
    client.connect()
    if inv.erp_external_id:
        return _record_success(db, operation, inv, client, int(inv.erp_external_id.split(":")[-1]))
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
        _require_sender_email(client)
        values = _bill_values(
            client, db, inv, po_erp_id=po_erp_id, partner_erp_id=partner_erp, prism_ref=prism_ref
        )
        _claim_for_write(db, operation)
        bill_id = _create_bill(client, values, operation)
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
            op.last_error = repr(exc)
        else:
            _schedule_retry(op, exc)
        raise
