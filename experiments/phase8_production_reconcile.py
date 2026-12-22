"""Build reconciliation snapshots from extraction + procurement fixtures (no GT entity oracles)."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from prism_intelligence.reconciliation.engine import ThreeWayReconciliationEngine
from prism_intelligence.reconciliation.types import (
    GoodsReceiptLineSnapshot,
    GoodsReceiptSnapshot,
    InvoiceLineSnapshot,
    InvoiceSnapshot,
    PurchaseOrderLineSnapshot,
    PurchaseOrderSnapshot,
    TolerancePolicyConfig,
)


def _d(v: str | float | None) -> Decimal:
    return Decimal(str(v or "0"))


def _field(fields: dict, key: str) -> str | None:
    raw = fields.get(key)
    if isinstance(raw, dict):
        return str(raw.get("value") or raw.get("normalized") or raw.get("raw") or "") or None
    return str(raw) if raw is not None else None


def entity_matching_with_ids(payload: dict, matcher) -> dict:
    """Production matcher with selected_ids for reconciliation wiring."""
    from experiments.benchmark_eval import BENCHMARK_TENANT
    from prism_intelligence.matching.types import EntityQuery

    fields = payload.get("fields") or {}
    vendor_fv = fields.get("vendor") or {}
    vendor_text = vendor_fv.get("normalized") or vendor_fv.get("value") or vendor_fv.get("raw") or ""
    supplier_result = matcher.match_supplier(EntityQuery(tenant_id=BENCHMARK_TENANT, raw_text=vendor_text))
    line_matches = []
    for idx, row in enumerate(payload.get("line_items") or []):
        sku = row.get("sku") or ""
        desc = row.get("description") or ""
        product_result = matcher.match_product(
            EntityQuery(
                tenant_id=BENCHMARK_TENANT,
                raw_text=sku or desc,
                sku=sku,
                supplier_id=supplier_result.selected_id,
                supplier_name=vendor_text,
            )
        )
        line_matches.append(
            {
                "line_index": idx,
                "status": product_result.status.value,
                "auto_matched": product_result.auto_matched,
                "confidence": product_result.confidence,
                "selected_id": product_result.selected_id,
            }
        )
    return {
        "supplier": {
            "status": supplier_result.status.value,
            "auto_matched": supplier_result.auto_matched,
            "confidence": supplier_result.confidence,
            "selected_id": supplier_result.selected_id,
        },
        "line_items": line_matches,
    }


def run_production_reconciliation(
    pred: dict,
    *,
    procurement_by_po: dict[str, dict],
    policy: TolerancePolicyConfig | None = None,
) -> dict[str, Any]:
    fields = pred.get("fields") or {}
    em = pred.get("entity_matching") or {}
    po_ref = _field(fields, "po_reference") or _field(fields, "po_number")
    fixture = procurement_by_po.get(po_ref) if po_ref else None

    supplier_id = (em.get("supplier") or {}).get("selected_id")
    if not supplier_id:
        return {
            "outcome": "failed",
            "critical_exception_count": 1,
            "line_results": [],
            "reason": "supplier_not_matched",
        }

    inv_lines: list[InvoiceLineSnapshot] = []
    em_lines = {m["line_index"]: m for m in em.get("line_items") or []}
    for idx, li in enumerate(pred.get("line_items") or []):
        em_li = em_lines.get(idx) or {}
        product_id = em_li.get("selected_id")
        po_line_id = None
        if fixture and product_id:
            for pol in fixture["purchase_order"]["lines"]:
                if pol["product_id"] == product_id:
                    po_line_id = pol["id"]
                    break
        qty = _d(li.get("quantity") or li.get("qty") or 0)
        unit = _d(li.get("unit_price") or 0)
        inv_lines.append(
            InvoiceLineSnapshot(
                id=f"pred_ln_{idx}",
                line_index=idx,
                product_id=product_id,
                po_line_id=po_line_id,
                description=str(li.get("description") or li.get("sku") or ""),
                quantity=qty,
                unit_price=unit,
                uom_code="ea",
                line_subtotal=qty * unit if li.get("line_total") is None else _d(li["line_total"]),
                entity_match_status=em_li.get("status"),
            )
        )

    invoice = InvoiceSnapshot(
        id="pred_inv",
        supplier_id=supplier_id,
        invoice_number=_field(fields, "invoice_number") or "unknown",
        currency=_field(fields, "currency") or "USD",
        po_reference=po_ref,
        lines=inv_lines,
        subtotal=_d(_field(fields, "subtotal")),
        tax_total=_d(_field(fields, "tax")),
        freight_total=Decimal("0"),
        grand_total=_d(_field(fields, "total") or _field(fields, "total_due")),
        extraction_has_critical_error=bool(pred.get("validation_errors")),
    )

    po_snap = None
    grs: list[GoodsReceiptSnapshot] = []
    if fixture:
        po = fixture["purchase_order"]
        po_snap = PurchaseOrderSnapshot(
            id=po["id"],
            supplier_id=po["supplier_id"],
            name=po["name"],
            currency=po["currency"],
            lines=[
                PurchaseOrderLineSnapshot(
                    id=ln["id"],
                    product_id=ln["product_id"],
                    sequence=seq,
                    ordered_qty=_d(ln["ordered_qty"]),
                    received_qty=_d(ln["received_qty"]),
                    previously_invoiced_qty=_d(ln.get("previously_invoiced_qty", "0")),
                    unit_price=_d(ln["unit_price"]),
                    uom_code=ln.get("uom_code", "ea"),
                    currency=po["currency"],
                )
                for seq, ln in enumerate(po["lines"])
            ],
        )
        for gr in fixture.get("goods_receipts", []):
            grs.append(
                GoodsReceiptSnapshot(
                    id=gr["id"],
                    supplier_id=gr["supplier_id"],
                    po_id=gr["po_id"],
                    lines=[
                        GoodsReceiptLineSnapshot(
                            id=ln["id"],
                            product_id=ln["product_id"],
                            po_line_id=ln.get("po_line_id"),
                            received_qty=_d(ln["received_qty"]),
                        )
                        for ln in gr["lines"]
                    ],
                )
            )

    engine = ThreeWayReconciliationEngine()
    pol = policy or TolerancePolicyConfig(
        quantity_abs_tolerance=_d("0.01"),
        quantity_pct_tolerance=_d("0.01"),
        unit_price_abs_tolerance=_d("0.02"),
        unit_price_pct_tolerance=_d("0.01"),
        line_amount_abs_tolerance=_d("0.06"),
        header_total_abs_tolerance=_d("0.15"),
    )
    from prism_intelligence.reconciliation.types import ReconciliationContext

    ctx = ReconciliationContext(
        invoice=invoice,
        purchase_order=po_snap,
        goods_receipts=grs,
        policy=pol,
        other_invoiced_qty_by_po_line={},
    )
    result = engine.reconcile(ctx)
    critical = sum(1 for e in result.exceptions if e.severity == "critical")
    return {
        "outcome": result.outcome.value,
        "critical_exception_count": critical,
        "exception_count": len(result.exceptions),
        "exception_reasons": sorted({e.reason.value for e in result.exceptions}),
        "line_results": [
            lr.model_dump() if hasattr(lr, "model_dump") else getattr(lr, "__dict__", {})
            for lr in result.line_results
        ],
        "po_reference_used": po_ref,
        "fixture_found": fixture is not None,
    }


def reconciliation_block_to_payload(block: dict[str, Any]) -> dict[str, Any]:
    return {
        "outcome": block.get("outcome"),
        "critical_exception_count": block.get("critical_exception_count", 0),
        "exception_count": block.get("exception_count", 0),
    }