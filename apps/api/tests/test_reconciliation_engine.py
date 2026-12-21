from decimal import Decimal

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


def _ctx(**kwargs) -> ReconciliationContext:
    defaults = dict(
        invoice=kwargs["invoice"],
        purchase_order=kwargs.get("purchase_order"),
        goods_receipts=kwargs.get("goods_receipts", []),
        policy=TolerancePolicyConfig(),
        other_invoiced_qty_by_po_line=kwargs.get("other", {}),
    )
    return ReconciliationContext(**defaults)


def test_three_way_pass():
    pol = PurchaseOrderLineSnapshot(
        id="pol1",
        product_id="p1",
        sequence=1,
        ordered_qty=Decimal("10"),
        received_qty=Decimal("10"),
        previously_invoiced_qty=Decimal("0"),
        unit_price=Decimal("10"),
        uom_code="ea",
        currency="USD",
    )
    inv = InvoiceSnapshot(
        id="inv1",
        supplier_id="sup1",
        invoice_number="A1",
        currency="USD",
        po_reference="PO1",
        lines=[
            InvoiceLineSnapshot(
                id="il1",
                line_index=0,
                product_id="p1",
                po_line_id="pol1",
                description="Widget",
                quantity=Decimal("10"),
                unit_price=Decimal("10"),
                uom_code="ea",
                line_subtotal=Decimal("100"),
                entity_match_status="confident",
            )
        ],
        subtotal=Decimal("100"),
        tax_total=Decimal("8"),
        freight_total=Decimal("0"),
        grand_total=Decimal("108"),
    )
    ctx = _ctx(
        invoice=inv,
        purchase_order=PurchaseOrderSnapshot(id="po1", supplier_id="sup1", name="PO1", currency="USD", lines=[pol]),
        goods_receipts=[
            GoodsReceiptSnapshot(
                id="gr1",
                supplier_id="sup1",
                po_id="po1",
                lines=[
                    GoodsReceiptLineSnapshot(
                        id="grl1", product_id="p1", po_line_id="pol1", received_qty=Decimal("10")
                    )
                ],
            )
        ],
    )
    result = ThreeWayReconciliationEngine().reconcile(ctx)
    assert result.outcome == ReconciliationOutcome.PASSED


def test_overbilling_blocked():
    pol = PurchaseOrderLineSnapshot(
        id="pol1",
        product_id="p1",
        sequence=1,
        ordered_qty=Decimal("5"),
        received_qty=Decimal("5"),
        previously_invoiced_qty=Decimal("0"),
        unit_price=Decimal("10"),
        uom_code="ea",
        currency="USD",
    )
    inv = InvoiceSnapshot(
        id="inv1",
        supplier_id="sup1",
        invoice_number="A1",
        currency="USD",
        po_reference="PO1",
        lines=[
            InvoiceLineSnapshot(
                id="il1",
                line_index=0,
                product_id="p1",
                po_line_id="pol1",
                description="Widget",
                quantity=Decimal("6"),
                unit_price=Decimal("10"),
                uom_code="ea",
                line_subtotal=Decimal("60"),
                entity_match_status="confident",
            )
        ],
        subtotal=Decimal("60"),
        tax_total=Decimal("0"),
        freight_total=Decimal("0"),
        grand_total=Decimal("60"),
    )
    ctx = _ctx(
        invoice=inv,
        purchase_order=PurchaseOrderSnapshot(id="po1", supplier_id="sup1", name="PO1", currency="USD", lines=[pol]),
        goods_receipts=[
            GoodsReceiptSnapshot(
                id="gr1",
                supplier_id="sup1",
                po_id="po1",
                lines=[
                    GoodsReceiptLineSnapshot(
                        id="grl1", product_id="p1", po_line_id="pol1", received_qty=Decimal("5")
                    )
                ],
            )
        ],
    )
    result = ThreeWayReconciliationEngine().reconcile(ctx)
    assert result.outcome == ReconciliationOutcome.BLOCKED
    assert any(e.severity == "critical" for e in result.exceptions)