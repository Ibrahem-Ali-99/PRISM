"""Evaluate deterministic reconciliation engine on manifest (dev+cal by default)."""

from __future__ import annotations

import json
import os
import time
from decimal import Decimal
from pathlib import Path

from prism_intelligence.reconciliation.engine import ThreeWayReconciliationEngine
from prism_intelligence.reconciliation.types import (
    GoodsReceiptLineSnapshot,
    GoodsReceiptSnapshot,
    InvoiceLineSnapshot,
    InvoiceSnapshot,
    PurchaseOrderLineSnapshot,
    PurchaseOrderSnapshot,
    ReconciliationContext,
    TolerancePolicyConfig,
)

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "benchmarks" / "reconciliation" / "manifest.json"
OUT = ROOT / "experiments" / "output" / "phase3b_reconciliation_benchmark.json"


def _d(s: str) -> Decimal:
    return Decimal(str(s))


def load_context(raw: dict) -> ReconciliationContext:
    inv = raw["invoice"]
    lines = [
        InvoiceLineSnapshot(
            id=ln["id"],
            line_index=ln["line_index"],
            product_id=ln.get("product_id"),
            po_line_id=ln.get("po_line_id"),
            description=ln.get("description", ""),
            quantity=_d(ln["quantity"]),
            unit_price=_d(ln["unit_price"]),
            uom_code=ln.get("uom_code"),
            line_subtotal=_d(ln.get("line_subtotal", "0")),
            entity_match_status=ln.get("entity_match_status"),
        )
        for ln in inv.get("lines", [])
    ]
    invoice = InvoiceSnapshot(
        id=inv["id"],
        supplier_id=inv["supplier_id"],
        invoice_number=inv["invoice_number"],
        currency=inv["currency"],
        po_reference=None,
        lines=lines,
        subtotal=_d(inv.get("subtotal", "0")),
        tax_total=_d(inv.get("tax_total", "0")),
        freight_total=_d(inv.get("freight_total", "0")),
        grand_total=_d(inv.get("grand_total", "0")),
        duplicate_of_invoice_id=inv.get("duplicate_of_invoice_id"),
    )
    po_snap = None
    if raw.get("purchase_order"):
        po = raw["purchase_order"]
        po_snap = PurchaseOrderSnapshot(
            id=po["id"],
            supplier_id=po["supplier_id"],
            name=po["name"],
            currency=po["currency"],
            lines=[
                PurchaseOrderLineSnapshot(
                    id=ln["id"],
                    product_id=ln["product_id"],
                    sequence=0,
                    ordered_qty=_d(ln["ordered_qty"]),
                    received_qty=_d(ln["received_qty"]),
                    previously_invoiced_qty=_d(ln.get("previously_invoiced_qty", "0")),
                    unit_price=_d(ln["unit_price"]),
                    uom_code=ln.get("uom_code", "ea"),
                    currency=po["currency"],
                )
                for ln in po.get("lines", [])
            ],
        )
    grs = []
    for gr in raw.get("goods_receipts", []):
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
                        returned_qty=_d(ln.get("returned_qty", "0")),
                    )
                    for ln in gr.get("lines", [])
                ],
            )
        )
    other = {k: _d(v) for k, v in (raw.get("other_invoiced_qty_by_po_line") or {}).items()}
    policy = TolerancePolicyConfig(
        quantity_abs_tolerance=Decimal("0.01"),
        quantity_pct_tolerance=Decimal("0.01"),
        unit_price_abs_tolerance=Decimal("0.02"),
        unit_price_pct_tolerance=Decimal("0.01"),
        line_amount_abs_tolerance=Decimal("0.06"),
        header_total_abs_tolerance=Decimal("0.15"),
    )
    return ReconciliationContext(
        invoice=invoice,
        purchase_order=po_snap,
        goods_receipts=grs,
        policy=policy,
        other_invoiced_qty_by_po_line=other,
    )


def main() -> None:
    if not MANIFEST.exists():
        raise SystemExit(f"Run generate_reconciliation_suite.py first ({MANIFEST})")
    data = json.loads(MANIFEST.read_text(encoding="utf-8"))
    evaluate_held_out = os.environ.get("PRISM_EVAL_HELD_OUT") == "1"
    splits = {"development", "calibration"}
    if evaluate_held_out:
        splits.add("held_out")

    engine = ThreeWayReconciliationEngine()
    correct_outcome = 0
    total = 0
    critical_expected = 0
    critical_detected = 0
    false_pass_critical = 0
    latencies: list[float] = []

    for case in data["cases"]:
        if case["split"] not in splits:
            continue
        total += 1
        t0 = time.perf_counter()
        result = engine.reconcile(load_context(case))
        latencies.append((time.perf_counter() - t0) * 1000)
        ok = result.outcome.value == case["expect_outcome"]
        if ok:
            correct_outcome += 1
        if case["expect_critical_exception"]:
            critical_expected += 1
            has_critical = any(e.severity == "critical" for e in result.exceptions)
            if has_critical:
                critical_detected += 1
            if result.outcome.value == "passed" and case["expect_critical_exception"]:
                false_pass_critical += 1
        elif result.outcome.value == "passed" and case["expect_outcome"] != "passed":
            false_pass_critical += 1

    latencies.sort()
    payload = {
        "manifest": str(MANIFEST),
        "cases_evaluated": total,
        "splits": sorted(splits),
        "decision_accuracy": round(correct_outcome / total, 4) if total else 0,
        "critical_violation_detection_rate": round(critical_detected / critical_expected, 4)
        if critical_expected
        else 1.0,
        "critical_false_passes": false_pass_critical,
        "median_latency_ms": round(latencies[len(latencies) // 2], 3) if latencies else 0,
        "p95_latency_ms": round(latencies[int(len(latencies) * 0.95)], 3) if latencies else 0,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(json.dumps(payload, indent=2))


if __name__ == "__main__":
    main()