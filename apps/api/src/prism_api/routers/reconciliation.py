from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from prism_api.db import get_db
from prism_api.deps import get_current_user, require_roles
from prism_api.models import (
    Document,
    GoodsReceipt,
    GoodsReceiptLine,
    PurchaseOrder,
    PurchaseOrderLine,
    ReconciliationRun,
    SupplierInvoice,
    TolerancePolicy,
    User,
    UserRole,
)
from prism_api.schemas_reconciliation import ReconciliationRunOut, ReconciliationWorkspaceOut
from prism_api.services.reconciliation import (
    ensure_default_tolerance_policy,
    materialize_supplier_invoice_from_document,
    reconcile_document,
    run_reconciliation,
)

router = APIRouter(prefix="/reconciliation", tags=["reconciliation"])


@router.post("/documents/{document_id}/run", response_model=ReconciliationRunOut)
def run_for_document(
    document_id: UUID,
    user: User = Depends(require_roles(UserRole.ADMIN, UserRole.REVIEWER)),
    db: Session = Depends(get_db),
) -> ReconciliationRun:
    doc = db.get(Document, document_id)
    if not doc or doc.tenant_id != user.tenant_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="document_not_found")
    run = reconcile_document(db, doc.id, user.tenant_id)
    if not run:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="reconciliation_prerequisites_missing")
    return run


@router.post("/invoices/{invoice_id}/run", response_model=ReconciliationRunOut)
def run_for_invoice(
    invoice_id: UUID,
    user: User = Depends(require_roles(UserRole.ADMIN, UserRole.REVIEWER)),
    db: Session = Depends(get_db),
) -> ReconciliationRun:
    inv = db.get(SupplierInvoice, invoice_id)
    if inv and inv.tenant_id == user.tenant_id and inv.document_id:
        # The invoice rows may predate a correction, so rebuild them from the document.
        return run_for_document(inv.document_id, user, db)
    return run_reconciliation(db, user.tenant_id, invoice_id)


@router.get("/documents/{document_id}/workspace", response_model=ReconciliationWorkspaceOut)
def workspace_for_document(
    document_id: UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ReconciliationWorkspaceOut:
    doc = db.get(Document, document_id)
    if not doc or doc.tenant_id != user.tenant_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="document_not_found")
    inv = db.scalar(
        select(SupplierInvoice).where(
            SupplierInvoice.document_id == document_id,
            SupplierInvoice.tenant_id == user.tenant_id,
        )
    )
    if not inv:
        inv = materialize_supplier_invoice_from_document(db, doc)
        db.commit()
    if not inv:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="invoice_not_materialized")

    policy = ensure_default_tolerance_policy(db, user.tenant_id)
    po = db.get(PurchaseOrder, inv.purchase_order_id) if inv.purchase_order_id else None
    pols = (
        db.scalars(select(PurchaseOrderLine).where(PurchaseOrderLine.purchase_order_id == po.id)).all()
        if po
        else []
    )
    grs = (
        db.scalars(select(GoodsReceipt).where(GoodsReceipt.purchase_order_id == po.id)).all() if po else []
    )
    gr_payload = []
    for gr in grs:
        lines = db.scalars(select(GoodsReceiptLine).where(GoodsReceiptLine.goods_receipt_id == gr.id)).all()
        gr_payload.append(
            {
                "id": str(gr.id),
                "name": gr.name,
                "lines": [
                    {
                        "product_id": str(l.product_id),
                        "po_line_id": str(l.purchase_order_line_id) if l.purchase_order_line_id else None,
                        "received_qty": str(l.received_qty),
                        "returned_qty": str(l.returned_qty),
                    }
                    for l in lines
                ],
            }
        )
    latest = db.scalar(
        select(ReconciliationRun)
        .where(ReconciliationRun.supplier_invoice_id == inv.id)
        .order_by(ReconciliationRun.created_at.desc())
    )
    return ReconciliationWorkspaceOut(
        invoice={
            "id": str(inv.id),
            "number": inv.invoice_number,
            "currency": inv.currency,
            "subtotal": str(inv.subtotal),
            "tax_total": str(inv.tax_total),
            "grand_total": str(inv.grand_total),
        },
        purchase_order={
            "id": str(po.id),
            "name": po.name,
            "currency": po.currency,
            "lines": [
                {
                    "id": str(l.id),
                    "product_id": str(l.product_id),
                    "ordered_qty": str(l.ordered_qty),
                    "received_qty": str(l.received_qty),
                    "previously_invoiced_qty": str(l.previously_invoiced_qty),
                    "unit_price": str(l.unit_price),
                }
                for l in pols
            ],
        }
        if po
        else None,
        goods_receipts=gr_payload,
        latest_run=ReconciliationRunOut.model_validate(latest) if latest else None,
        tolerance_policy={"version": policy.version, "config": policy.config},
    )