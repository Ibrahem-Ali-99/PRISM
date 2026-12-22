"""Production path: review payload -> stored invoice -> reconciliation. Bad extraction must be BLOCKED."""

from __future__ import annotations

import uuid
from decimal import Decimal

import pytest

from prism_api.db import SessionLocal
from prism_api.models import (
    CatalogProduct,
    CatalogSupplier,
    Document,
    DocumentEntityMatch,
    GoodsReceipt,
    GoodsReceiptLine,
    MatchResolutionStatus,
    PurchaseOrder,
    PurchaseOrderLine,
    PurchaseOrderState,
    ReconciliationOutcome,
    Tenant,
    User,
    UserRole,
)
from prism_api.security import hash_password
from prism_api.services.reconciliation import reconcile_document


def _line(qty: object = 10, unit_price: object = 12.5, **extra: object) -> dict:
    return {"sku": "A", "qty": qty, "unit_price": unit_price, **extra}


def _reconcile(lines: list[dict], **fields: str) -> tuple[ReconciliationOutcome, dict]:
    """Reconcile against a fully received PO for 10 units at 12.50 (125.00, no tax)."""
    header = {"vendor": "Sup", "subtotal": "125.00", "tax": "0.00", "total": "125.00", **fields}
    token = uuid.uuid4().hex
    db = SessionLocal()
    try:
        tenant = Tenant(name=f"T-{token[:8]}")
        db.add(tenant)
        db.flush()
        user = User(
            tenant_id=tenant.id, email=f"u-{token}@example.com", full_name="U",
            role=UserRole.REVIEWER, password_hash=hash_password("x"),
        )
        supplier = CatalogSupplier(tenant_id=tenant.id, name="Sup", normalized_name="sup")
        product = CatalogProduct(tenant_id=tenant.id, name="Widget")
        db.add_all([user, supplier, product])
        db.flush()
        po = PurchaseOrder(
            tenant_id=tenant.id, supplier_id=supplier.id, name=f"PO-{token[:8]}", currency="USD",
            state=PurchaseOrderState.DRAFT, erp_external_id=f"odoo:purchase.order:{token[:8]}",
        )
        db.add(po)
        db.flush()
        po_line = PurchaseOrderLine(
            tenant_id=tenant.id, purchase_order_id=po.id, product_id=product.id, ordered_qty=10,
            received_qty=10, unit_price=Decimal("12.5"), erp_external_id=f"l-{token}",
        )
        receipt = GoodsReceipt(
            tenant_id=tenant.id, supplier_id=supplier.id, purchase_order_id=po.id, name="GR",
            erp_external_id=f"g-{token}",
        )
        db.add_all([po_line, receipt])
        db.flush()
        document = Document(
            tenant_id=tenant.id, uploaded_by=user.id, filename="i.pdf", content_type="application/pdf",
            content_sha256=token, byte_size=1, storage_path="unused",
            review_payload={
                "fields": {
                    "po_reference": {"value": po.name},
                    **{key: {"value": value} for key, value in header.items()},
                },
                "line_items": lines,
            },
        )
        db.add_all([
            document,
            GoodsReceiptLine(
                tenant_id=tenant.id, goods_receipt_id=receipt.id, purchase_order_line_id=po_line.id,
                product_id=product.id, received_qty=10, erp_external_id=f"gl-{token}",
            ),
        ])
        db.flush()
        db.add(DocumentEntityMatch(
            tenant_id=tenant.id, document_id=document.id, entity_type="supplier",
            status=MatchResolutionStatus.CONFIDENT, selected_supplier_id=supplier.id, payload={},
        ))
        for index in range(len(lines)):
            db.add(DocumentEntityMatch(
                tenant_id=tenant.id, document_id=document.id, entity_type="product", line_index=index,
                status=MatchResolutionStatus.CONFIDENT, selected_product_id=product.id, payload={},
            ))
        db.commit()
        run = reconcile_document(db, document.id, tenant.id)
        db.commit()
        db.refresh(document)
        return run.outcome, document.review_payload
    finally:
        db.close()



def _outcome(lines: list[dict], **fields: str) -> ReconciliationOutcome:
    return _reconcile(lines, **fields)[0]

def test_correct_invoice_passes():
    assert _outcome([_line(line_total=125.0)]) == ReconciliationOutcome.PASSED


@pytest.mark.parametrize(
    "lines, fields",
    [
        pytest.param([], {}, id="no-lines"),
        pytest.param([_line(2)], {}, id="partial-lines"),
        pytest.param([_line(2)], {"subtotal": ""}, id="partial-lines-no-subtotal"),
        pytest.param([_line(2)], {"subtotal": "25.00"}, id="partial-lines-subtotal-misread-too"),
        pytest.param([_line(None)], {"subtotal": "", "total": ""}, id="no-quantity-no-header"),
        pytest.param([_line(None)], {}, id="quantity-missing"),
        pytest.param([_line("10 pcs")], {}, id="quantity-not-a-number"),
        pytest.param([_line("NaN")], {}, id="quantity-nan"),
        pytest.param([_line(4, quantity=10)], {}, id="quantity-keys-conflict"),
        pytest.param([_line(12)], {"subtotal": "150.00", "total": "150.00"}, id="more-than-received"),
        pytest.param([_line(), _line(0)], {}, id="zero-quantity-line"),
        pytest.param([_line(10, line_total=25.0)], {}, id="quantity-disagrees-with-line-total"),
    ],
)
def test_bad_extraction_is_blocked(lines: list[dict], fields: dict):
    assert _outcome(lines, **fields) == ReconciliationOutcome.BLOCKED


def test_freight_explains_the_grand_total():
    assert _outcome([_line()], freight="10.00", total="135.00") == ReconciliationOutcome.PASSED


@pytest.mark.parametrize("price", [13.5, 11.5], ids=["above-po", "below-po"])
def test_unexplained_price_gap_is_not_automatically_ready(price: float):
    """A person may still approve the variance, but it never counts as ready without review."""
    total = f"{price * 10:.2f}"
    outcome, payload = _reconcile([_line(10, price)], subtotal=total, total=total)

    assert outcome == ReconciliationOutcome.WARNING
    readiness = payload["approval_readiness"]
    assert readiness["ready_for_approval_without_correction"] is False
    assert "reconciliation_price_discrepancy" in readiness["reasons"]
    assert not readiness.get("requires_human_intervention")


def test_matching_price_adds_no_price_blocker():
    _, payload = _reconcile([_line()])
    assert "reconciliation_price_discrepancy" not in (payload.get("approval_readiness") or {}).get("reasons", [])
