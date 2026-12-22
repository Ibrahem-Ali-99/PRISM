"""An invoice whose lines were not (fully) extracted must never pass three-way reconciliation."""

from __future__ import annotations

import uuid
from decimal import Decimal

import pytest
from sqlalchemy import select

from prism_api.db import SessionLocal
from prism_api.models import (
    CatalogSupplier,
    Document,
    DocumentEntityMatch,
    MatchResolutionStatus,
    SupplierInvoiceLine,
    Tenant,
    User,
    UserRole,
)
from prism_api.security import hash_password
from prism_api.services.reconciliation import materialize_supplier_invoice_from_document
from prism_intelligence.calibration import assess_approval_readiness
from prism_intelligence.reconciliation.engine import ThreeWayReconciliationEngine
from prism_intelligence.reconciliation.types import (
    GoodsReceiptLineSnapshot,
    GoodsReceiptSnapshot,
    InvoiceLineSnapshot,
    InvoiceSnapshot,
    PurchaseOrderLineSnapshot,
    PurchaseOrderSnapshot,
    ReconciliationContext,
    ReconciliationOutcome,
    TolerancePolicyConfig,
)


def _reconcile(*, lines: list[tuple[str, str]], subtotal: str):
    """Reconcile (quantity, unit_price) lines against a PO for 10 units at 12.50."""
    po_line = PurchaseOrderLineSnapshot(
        id="pol1", product_id="p1", sequence=1, ordered_qty=Decimal("10"), received_qty=Decimal("10"),
        previously_invoiced_qty=Decimal("0"), unit_price=Decimal("12.50"), uom_code="ea", currency="USD",
    )
    invoice = InvoiceSnapshot(
        id="inv1", supplier_id="sup1", invoice_number="A1", currency="USD", po_reference="PO1",
        lines=[
            InvoiceLineSnapshot(
                id=f"il{i}", line_index=i, product_id="p1", po_line_id="pol1", description="Widget",
                quantity=Decimal(qty), unit_price=Decimal(price), uom_code="ea",
                line_subtotal=Decimal(qty) * Decimal(price), entity_match_status="confident",
            )
            for i, (qty, price) in enumerate(lines)
        ],
        subtotal=Decimal(subtotal), tax_total=Decimal("0"), freight_total=Decimal("0"),
        grand_total=Decimal(subtotal),
    )
    receipt = GoodsReceiptSnapshot(
        id="gr1", supplier_id="sup1", po_id="po1",
        lines=[GoodsReceiptLineSnapshot(id="grl1", product_id="p1", po_line_id="pol1", received_qty=Decimal("10"))],
    )
    return ThreeWayReconciliationEngine().reconcile(
        ReconciliationContext(
            invoice=invoice,
            purchase_order=PurchaseOrderSnapshot(
                id="po1", supplier_id="sup1", name="PO1", currency="USD", lines=[po_line]
            ),
            goods_receipts=[receipt],
            policy=TolerancePolicyConfig(),
            other_invoiced_qty_by_po_line={},
        )
    )


def test_invoice_without_lines_is_blocked():
    result = _reconcile(lines=[], subtotal="99999.00")
    assert result.outcome == ReconciliationOutcome.BLOCKED
    assert any(e.severity == "critical" for e in result.exceptions)


def test_lines_not_adding_up_to_subtotal_are_blocked():
    result = _reconcile(lines=[("2", "12.50")], subtotal="125.00")
    assert result.outcome == ReconciliationOutcome.BLOCKED
    assert any(e.severity == "critical" for e in result.exceptions)


def test_invoice_without_lines_is_not_ready():
    readiness = assess_approval_readiness({"document_type": "invoice", "fields": {}, "line_items": []})
    assert "missing_line_items" in readiness.reasons


@pytest.mark.parametrize("quantity_key", ["qty", "quantity"])
def test_materialized_lines_keep_the_quantity(quantity_key: str):
    """The extractor writes `qty`; reviewer and seed payloads write `quantity`."""
    db = SessionLocal()
    try:
        tenant = Tenant(name=f"T-{uuid.uuid4().hex[:8]}")
        db.add(tenant)
        db.flush()
        user = User(
            tenant_id=tenant.id, email=f"u-{uuid.uuid4().hex}@example.com", full_name="U",
            role=UserRole.REVIEWER, password_hash=hash_password("x"),
        )
        supplier = CatalogSupplier(tenant_id=tenant.id, name="Sup", normalized_name="sup")
        db.add_all([user, supplier])
        db.flush()
        document = Document(
            tenant_id=tenant.id, uploaded_by=user.id, filename="i.pdf", content_type="application/pdf",
            content_sha256=uuid.uuid4().hex, byte_size=1, storage_path="unused",
            review_payload={
                "fields": {"vendor": {"value": "Sup"}, "subtotal": {"value": "125.00"}},
                "line_items": [{quantity_key: 10.0, "unit_price": 12.5}],
            },
        )
        db.add(document)
        db.flush()
        db.add(DocumentEntityMatch(
            tenant_id=tenant.id, document_id=document.id, entity_type="supplier",
            status=MatchResolutionStatus.CONFIDENT, selected_supplier_id=supplier.id, payload={},
        ))
        db.flush()

        invoice = materialize_supplier_invoice_from_document(db, document)

        line = db.scalar(select(SupplierInvoiceLine).where(SupplierInvoiceLine.supplier_invoice_id == invoice.id))
        assert Decimal(str(line.quantity)) == Decimal("10")
        assert Decimal(str(line.line_subtotal)) == Decimal("125")
    finally:
        db.rollback()
        db.close()
