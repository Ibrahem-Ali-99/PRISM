"""Three-way reconciliation orchestration and exception persistence."""

from __future__ import annotations

import time
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from prism_intelligence.reconciliation import ThreeWayReconciliationEngine
from prism_intelligence.calibration import PRICE_DISCREPANCY_BLOCKER
from prism_intelligence.reconciliation.types import (
    ExceptionReason,
    GoodsReceiptLineSnapshot,
    GoodsReceiptSnapshot,
    InvoiceLineSnapshot,
    InvoiceSnapshot,
    PurchaseOrderLineSnapshot,
    PurchaseOrderSnapshot,
    ReconciliationContext,
    TolerancePolicyConfig,
)

from prism_api.models import (
    Document,
    DocumentEntityMatch,
    ExceptionSeverity,
    ExceptionWorkflowStatus,
    GoodsReceipt,
    GoodsReceiptLine,
    PurchaseOrder,
    PurchaseOrderLine,
    ReconciliationExceptionRecord,
    ReconciliationOutcome,
    ReconciliationRun,
    ReconciliationRunStatus,
    SupplierInvoice,
    SupplierInvoiceLine,
    TolerancePolicy,
)


def ensure_default_tolerance_policy(db: Session, tenant_id: UUID) -> TolerancePolicy:
    active = db.scalar(
        select(TolerancePolicy).where(TolerancePolicy.tenant_id == tenant_id, TolerancePolicy.is_active.is_(True))
    )
    if active:
        return active
    row = TolerancePolicy(
        tenant_id=tenant_id,
        version=1,
        is_active=True,
        name="Default Phase 3B",
        config={
            "quantity_abs_tolerance": "0.001",
            "quantity_pct_tolerance": "0.01",
            "unit_price_abs_tolerance": "0.01",
            "unit_price_pct_tolerance": "0.01",
            "line_amount_abs_tolerance": "0.05",
            "header_total_abs_tolerance": "0.10",
        },
    )
    db.add(row)
    db.flush()
    return row


def _policy_from_row(row: TolerancePolicy) -> TolerancePolicyConfig:
    c = row.config
    return TolerancePolicyConfig(
        quantity_abs_tolerance=Decimal(str(c.get("quantity_abs_tolerance", 0))),
        quantity_pct_tolerance=Decimal(str(c.get("quantity_pct_tolerance", 0))),
        unit_price_abs_tolerance=Decimal(str(c.get("unit_price_abs_tolerance", "0.01"))),
        unit_price_pct_tolerance=Decimal(str(c.get("unit_price_pct_tolerance", "0.01"))),
        line_amount_abs_tolerance=Decimal(str(c.get("line_amount_abs_tolerance", "0.05"))),
        header_total_abs_tolerance=Decimal(str(c.get("header_total_abs_tolerance", "0.10"))),
        policy_version=row.version,
    )


def invalidate_reconciliation_for_document(db: Session, document_id: UUID, tenant_id: UUID) -> int:
    inv = db.scalar(
        select(SupplierInvoice).where(SupplierInvoice.document_id == document_id, SupplierInvoice.tenant_id == tenant_id)
    )
    if not inv:
        return 0
    result = db.execute(
        update(ReconciliationRun)
        .where(
            ReconciliationRun.supplier_invoice_id == inv.id,
            ReconciliationRun.tenant_id == tenant_id,
            ReconciliationRun.status == ReconciliationRunStatus.SUCCEEDED,
        )
        .values(status=ReconciliationRunStatus.STALE)
    )
    return result.rowcount or 0


def _review_field(fields: dict, key: str, default: str | None = None) -> str | None:
    raw = fields.get(key)
    if isinstance(raw, dict):
        return str(raw.get("value") or raw.get("normalized") or raw.get("raw") or default or "")
    if raw is None:
        return default
    return str(raw)


def _line_decimal(value: object) -> Decimal:
    """Unreadable or non-finite values become 0, which reconciliation blocks."""
    try:
        number = Decimal(str(value))
    except InvalidOperation:
        return Decimal("0")
    return number if number.is_finite() else Decimal("0")


def _line_quantity(line: dict) -> Decimal:
    """The extractor and review editor write `qty`; seed data writes `quantity`. Disagreement is unreadable."""
    values = {_line_decimal(line[key]) for key in ("qty", "quantity") if line.get(key) is not None}
    return values.pop() if len(values) == 1 else Decimal("0")


def materialize_supplier_invoice_from_document(db: Session, document: Document) -> SupplierInvoice | None:
    payload = document.review_payload or {}
    fields = payload.get("fields") or {}
    vendor = _review_field(fields, "vendor")
    inv_no = _review_field(fields, "invoice_number") or _review_field(fields, "invoice_no") or document.filename
    if not vendor:
        return None

    em_supplier = db.scalar(
        select(DocumentEntityMatch).where(
            DocumentEntityMatch.document_id == document.id,
            DocumentEntityMatch.entity_type == "supplier",
        )
    )
    if not em_supplier or not em_supplier.selected_supplier_id:
        return None

    po_ref = _review_field(fields, "po_reference") or _review_field(fields, "po_number")
    po = None
    if po_ref:
        po = db.scalar(
            select(PurchaseOrder).where(
                PurchaseOrder.tenant_id == document.tenant_id,
                PurchaseOrder.name == str(po_ref),
            )
        )

    existing = db.scalar(
        select(SupplierInvoice).where(
            SupplierInvoice.tenant_id == document.tenant_id,
            SupplierInvoice.document_id == document.id,
        )
    )
    line_items = payload.get("line_items") or []
    subtotal = Decimal(str(_review_field(fields, "subtotal", "0") or "0"))
    tax = Decimal(str(_review_field(fields, "tax_total") or _review_field(fields, "tax") or "0"))
    total = Decimal(str(_review_field(fields, "total_due") or _review_field(fields, "total") or "0"))
    freight = Decimal(str(_review_field(fields, "freight", "0") or "0"))
    # Never derive the subtotal from the lines: it is what they are checked against.
    if not subtotal and total:
        subtotal = total - tax - freight

    dup = db.scalar(
        select(SupplierInvoice).where(
            SupplierInvoice.tenant_id == document.tenant_id,
            SupplierInvoice.supplier_id == em_supplier.selected_supplier_id,
            SupplierInvoice.invoice_number == str(inv_no),
            SupplierInvoice.id != (existing.id if existing else None),
        )
    )

    if existing:
        inv = existing
        inv.supplier_id = em_supplier.selected_supplier_id
        inv.invoice_number = str(inv_no)
        inv.purchase_order_id = po.id if po else None
        inv.subtotal = subtotal
        inv.tax_total = tax
        inv.freight_total = freight
        inv.grand_total = total or (subtotal + tax)
        inv.duplicate_of_id = dup.id if dup else None
        db.execute(
            SupplierInvoiceLine.__table__.delete().where(SupplierInvoiceLine.supplier_invoice_id == inv.id)
        )
    else:
        inv = SupplierInvoice(
            tenant_id=document.tenant_id,
            supplier_id=em_supplier.selected_supplier_id,
            document_id=document.id,
            purchase_order_id=po.id if po else None,
            invoice_number=str(inv_no),
            currency=(po.currency if po else "USD"),
            subtotal=subtotal,
            tax_total=tax,
            freight_total=freight,
            grand_total=total or (subtotal + tax),
            duplicate_of_id=dup.id if dup else None,
        )
        db.add(inv)
        db.flush()

    entity_lines = {
        m.line_index: m
        for m in db.scalars(
            select(DocumentEntityMatch).where(
                DocumentEntityMatch.document_id == document.id,
                DocumentEntityMatch.entity_type == "product",
            )
        )
    }
    for idx, li in enumerate(line_items):
        em = entity_lines.get(idx)
        po_line_id = None
        if po:
            pols_on_po = db.scalars(select(PurchaseOrderLine).where(PurchaseOrderLine.purchase_order_id == po.id)).all()
            if em and em.selected_product_id:
                pol = db.scalar(
                    select(PurchaseOrderLine).where(
                        PurchaseOrderLine.purchase_order_id == po.id,
                        PurchaseOrderLine.product_id == em.selected_product_id,
                    )
                )
                po_line_id = pol.id if pol else None
            if not po_line_id and len(pols_on_po) == 1:
                po_line_id = pols_on_po[0].id
        qty = _line_quantity(li)
        unit_price = _line_decimal(li.get("unit_price"))
        printed_total = li.get("line_total")
        db.add(
            SupplierInvoiceLine(
                tenant_id=document.tenant_id,
                supplier_invoice_id=inv.id,
                line_index=idx,
                product_id=em.selected_product_id if em else None,
                purchase_order_line_id=po_line_id,
                description=str(li.get("description") or li.get("name") or f"Line {idx + 1}"),
                quantity=qty,
                unit_price=unit_price,
                uom_code=li.get("uom"),
                line_subtotal=qty * unit_price if printed_total is None else _line_decimal(printed_total),
                entity_match_status=em.status.value if em else None,
            )
        )
    db.flush()
    return inv


def invoice_snapshot(inv: SupplierInvoice, lines_db: list[SupplierInvoiceLine]) -> InvoiceSnapshot:
    invoice_lines = [
        InvoiceLineSnapshot(
            id=str(ln.id),
            line_index=ln.line_index,
            product_id=str(ln.product_id) if ln.product_id else None,
            po_line_id=str(ln.purchase_order_line_id) if ln.purchase_order_line_id else None,
            description=ln.description,
            quantity=Decimal(str(ln.quantity)),
            unit_price=Decimal(str(ln.unit_price)),
            uom_code=ln.uom_code,
            line_subtotal=Decimal(str(ln.line_subtotal)),
            tax_amount=Decimal(str(ln.tax_amount)),
            entity_match_status=ln.entity_match_status,
        )
        for ln in lines_db
    ]
    inv_snap = InvoiceSnapshot(
        id=str(inv.id),
        supplier_id=str(inv.supplier_id),
        invoice_number=inv.invoice_number,
        currency=inv.currency,
        po_reference=None,
        lines=invoice_lines,
        subtotal=Decimal(str(inv.subtotal)),
        tax_total=Decimal(str(inv.tax_total)),
        freight_total=Decimal(str(inv.freight_total)),
        grand_total=Decimal(str(inv.grand_total)),
        duplicate_of_invoice_id=str(inv.duplicate_of_id) if inv.duplicate_of_id else None,
        extraction_has_critical_error=False,
    )
    return inv_snap


def _build_context(db: Session, tenant_id: UUID, inv: SupplierInvoice, policy: TolerancePolicy) -> ReconciliationContext:
    lines_db = db.scalars(
        select(SupplierInvoiceLine)
        .where(SupplierInvoiceLine.supplier_invoice_id == inv.id)
        .order_by(SupplierInvoiceLine.line_index)
    ).all()
    inv_snap = invoice_snapshot(inv, lines_db)

    po_snap = None
    if inv.purchase_order_id:
        po = db.get(PurchaseOrder, inv.purchase_order_id)
        if po and po.tenant_id == tenant_id:
            pols = db.scalars(select(PurchaseOrderLine).where(PurchaseOrderLine.purchase_order_id == po.id)).all()
            po_snap = PurchaseOrderSnapshot(
                id=str(po.id),
                supplier_id=str(po.supplier_id),
                name=po.name,
                currency=po.currency,
                lines=[
                    PurchaseOrderLineSnapshot(
                        id=str(pol.id),
                        product_id=str(pol.product_id),
                        sequence=pol.sequence,
                        ordered_qty=Decimal(str(pol.ordered_qty)),
                        received_qty=Decimal(str(pol.received_qty)),
                        previously_invoiced_qty=Decimal(str(pol.previously_invoiced_qty)),
                        unit_price=Decimal(str(pol.unit_price)),
                        uom_code=pol.uom_code,
                        currency=po.currency,
                        discount_pct=Decimal(str(pol.discount_pct or 0)),
                        line_subtotal=Decimal(str(pol.line_subtotal or 0)),
                    )
                    for pol in pols
                ],
            )

    receipts_snap: list[GoodsReceiptSnapshot] = []
    if inv.purchase_order_id:
        grs = db.scalars(select(GoodsReceipt).where(GoodsReceipt.purchase_order_id == inv.purchase_order_id)).all()
        for gr in grs:
            gr_lines = db.scalars(select(GoodsReceiptLine).where(GoodsReceiptLine.goods_receipt_id == gr.id)).all()
            receipts_snap.append(
                GoodsReceiptSnapshot(
                    id=str(gr.id),
                    supplier_id=str(gr.supplier_id),
                    po_id=str(gr.purchase_order_id),
                    lines=[
                        GoodsReceiptLineSnapshot(
                            id=str(gln.id),
                            product_id=str(gln.product_id),
                            po_line_id=str(gln.purchase_order_line_id) if gln.purchase_order_line_id else None,
                            received_qty=Decimal(str(gln.received_qty)),
                            returned_qty=Decimal(str(gln.returned_qty or 0)),
                            uom_code=gln.uom_code,
                        )
                        for gln in gr_lines
                    ],
                )
            )

    other_qty: dict[str, Decimal] = {}
    if inv.purchase_order_id:
        rows = db.execute(
            select(SupplierInvoiceLine.purchase_order_line_id, func.sum(SupplierInvoiceLine.quantity))
            .join(SupplierInvoice)
            .where(
                SupplierInvoice.tenant_id == tenant_id,
                SupplierInvoice.purchase_order_id == inv.purchase_order_id,
                SupplierInvoice.id != inv.id,
                SupplierInvoiceLine.purchase_order_line_id.is_not(None),
            )
            .group_by(SupplierInvoiceLine.purchase_order_line_id)
        )
        for pol_id, qty_sum in rows:
            if pol_id:
                other_qty[str(pol_id)] = Decimal(str(qty_sum or 0))

    return ReconciliationContext(
        invoice=inv_snap,
        purchase_order=po_snap,
        goods_receipts=receipts_snap,
        policy=_policy_from_row(policy),
        other_invoiced_qty_by_po_line=other_qty,
    )


def run_reconciliation(db: Session, tenant_id: UUID, supplier_invoice_id: UUID) -> ReconciliationRun:
    inv = db.get(SupplierInvoice, supplier_invoice_id)
    if not inv or inv.tenant_id != tenant_id:
        raise ValueError("invoice_not_found")

    db.execute(
        update(ReconciliationRun)
        .where(
            ReconciliationRun.supplier_invoice_id == inv.id,
            ReconciliationRun.tenant_id == tenant_id,
            ReconciliationRun.status == ReconciliationRunStatus.SUCCEEDED,
        )
        .values(status=ReconciliationRunStatus.STALE)
    )
    from prism_api.services.approval import invalidate_approvals_for_invoice

    invalidate_approvals_for_invoice(db, inv.id, tenant_id)

    policy = ensure_default_tolerance_policy(db, tenant_id)
    run = ReconciliationRun(
        tenant_id=tenant_id,
        supplier_invoice_id=inv.id,
        tolerance_policy_id=policy.id,
        status=ReconciliationRunStatus.RUNNING,
        started_at=datetime.now(UTC),
    )
    db.add(run)
    db.flush()

    t0 = time.perf_counter()
    ctx = _build_context(db, tenant_id, inv, policy)
    engine = ThreeWayReconciliationEngine()
    result = engine.reconcile(ctx)
    duration_ms = int((time.perf_counter() - t0) * 1000)

    run.status = ReconciliationRunStatus.SUCCEEDED
    run.outcome = ReconciliationOutcome(result.outcome.value)
    run.result_payload = {
        "outcome": result.outcome.value,
        "summary": result.summary,
        "line_results": [
            {
                "line_index": lr.line_index,
                "outcome": lr.outcome.value,
                "ordered_qty": str(lr.ordered_qty) if lr.ordered_qty is not None else None,
                "received_qty": str(lr.received_qty) if lr.received_qty is not None else None,
                "previously_invoiced_qty": str(lr.previously_invoiced_qty)
                if lr.previously_invoiced_qty is not None
                else None,
                "invoiced_qty": str(lr.invoiced_qty),
                "remaining_qty": str(lr.remaining_qty) if lr.remaining_qty is not None else None,
                "unit_price_invoice": str(lr.unit_price_invoice),
                "unit_price_po": str(lr.unit_price_po) if lr.unit_price_po is not None else None,
            }
            for lr in result.line_results
        ],
    }
    run.duration_ms = duration_ms
    run.finished_at = datetime.now(UTC)

    for exc in result.exceptions:
        db.add(
            ReconciliationExceptionRecord(
                tenant_id=tenant_id,
                reconciliation_run_id=run.id,
                supplier_invoice_id=inv.id,
                reason_code=exc.reason.value,
                severity=ExceptionSeverity(exc.severity),
                workflow_status=ExceptionWorkflowStatus.OPEN,
                line_index=exc.line_index,
                message=exc.message,
                expected_values=exc.expected,
                observed_values=exc.observed,
                evidence=exc.evidence,
            )
        )
    _record_price_readiness(db, inv, any(e.reason == ExceptionReason.PRICE_DISCREPANCY for e in result.exceptions))
    db.commit()
    db.refresh(run)
    return run


def _record_price_readiness(db: Session, inv: SupplierInvoice, has_price_gap: bool) -> None:
    """A price gap withdraws "ready without correction". It does not stop a person approving the variance."""
    document = db.get(Document, inv.document_id) if inv.document_id else None
    if not document or not isinstance(document.review_payload, dict):
        return
    readiness = dict(document.review_payload.get("approval_readiness") or {})
    reasons = [r for r in readiness.get("reasons") or [] if r != PRICE_DISCREPANCY_BLOCKER]
    if not has_price_gap and len(reasons) == len(readiness.get("reasons") or []):
        return
    readiness["reasons"] = reasons + ([PRICE_DISCREPANCY_BLOCKER] if has_price_gap else [])
    readiness["ready_for_approval_without_correction"] = not (
        has_price_gap or readiness.get("requires_human_intervention")
    )
    document.review_payload = {**document.review_payload, "approval_readiness": readiness}


def reconcile_document(db: Session, document_id: UUID, tenant_id: UUID) -> ReconciliationRun | None:
    doc = db.get(Document, document_id)
    if not doc or doc.tenant_id != tenant_id:
        return None
    from prism_api.services.approval import invalidate_approvals_for_invoice

    existing = db.scalar(
        select(SupplierInvoice).where(SupplierInvoice.tenant_id == tenant_id, SupplierInvoice.document_id == doc.id)
    )
    if existing:  # revoke first, in the same transaction that rewrites the invoice
        invalidate_approvals_for_invoice(db, existing.id, tenant_id)
    inv = materialize_supplier_invoice_from_document(db, doc)
    if not inv:
        return None
    return run_reconciliation(db, tenant_id, inv.id)