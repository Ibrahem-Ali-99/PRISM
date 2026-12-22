"""Pre-sync validation — stale ERP state and approval freshness."""

from __future__ import annotations

from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from prism_api.models import (
    ApprovalStatus,
    PurchaseOrder,
    PurchaseOrderLine,
    ReconciliationApproval,
    ReconciliationRun,
    ReconciliationRunStatus,
    SupplierInvoice,
    SupplierInvoiceLine,
    TolerancePolicy,
)
from prism_api.services.odoo_client import OdooClient
from prism_api.services.reconciliation import _policy_from_row, invoice_snapshot
from prism_intelligence.reconciliation.engine import line_integrity_exceptions


def revalidate_before_erp_sync(db: Session, *, operation) -> None:
    approval = db.get(ReconciliationApproval, operation.approval_id)
    if not approval or approval.status != ApprovalStatus.APPROVED:
        raise PermissionError("approval_not_approved")
    run = db.get(ReconciliationRun, approval.reconciliation_run_id)
    if not run or run.status == ReconciliationRunStatus.STALE:
        raise ValueError("reconciliation_stale")
    inv = db.get(SupplierInvoice, operation.supplier_invoice_id)
    if not inv or inv.tenant_id != operation.tenant_id:
        raise ValueError("invoice_not_found")
    # Approvals recorded before these checks existed must not reach the ERP.
    policy_row = db.get(TolerancePolicy, run.tolerance_policy_id)
    stored_lines = db.scalars(
        select(SupplierInvoiceLine).where(SupplierInvoiceLine.supplier_invoice_id == inv.id)
    ).all()
    problems = line_integrity_exceptions(invoice_snapshot(inv, stored_lines), _policy_from_row(policy_row))
    if problems:
        raise ValueError(f"invoice_lines_invalid:{problems[0].message}")

    if not inv.purchase_order_id:
        raise ValueError("missing_purchase_order")

    po = db.get(PurchaseOrder, inv.purchase_order_id)
    if not po or po.tenant_id != operation.tenant_id:
        raise ValueError("purchase_order_not_found")

    client = OdooClient.from_settings(integration=True)
    client.connect()
    po_erp_id = int(po.erp_external_id.split(":")[-1])
    po_rows = client.execute_kw(
        "purchase.order",
        "read",
        [[po_erp_id]],
        {"fields": ["state", "name"]},
        allow_write=False,
    )
    if not po_rows:
        raise ValueError("odoo_po_missing")
    if po_rows[0].get("state") not in {"purchase", "done"}:
        raise ValueError(f"odoo_po_not_open:{po_rows[0].get('state')}")

    pols = db.scalars(
        select(PurchaseOrderLine).where(PurchaseOrderLine.purchase_order_id == po.id)
    ).all()
    inv_lines = db.scalars(
        select(SupplierInvoiceLine).where(SupplierInvoiceLine.supplier_invoice_id == inv.id)
    ).all()

    for pol in pols:
        odoo_line_id = int(pol.erp_external_id.split(":")[-1])
        row = client.execute_kw(
            "purchase.order.line",
            "read",
            [[odoo_line_id]],
            {"fields": ["qty_received", "qty_invoiced", "product_qty"]},
            allow_write=False,
        )[0]
        received = Decimal(str(row.get("qty_received") or 0))
        invoiced_odoo = Decimal(str(row.get("qty_invoiced") or 0))
        pol.received_qty = received
        pol.previously_invoiced_qty = invoiced_odoo
        prism_qty = sum(
            Decimal(str(ln.quantity))
            for ln in inv_lines
            if ln.purchase_order_line_id == pol.id
        )
        remaining = max(Decimal("0"), received - invoiced_odoo)
        if prism_qty > remaining:
            raise ValueError(
                f"stale_billable_qty:po_line={pol.id}:prism={prism_qty}:remaining={remaining}"
            )

    db.flush()