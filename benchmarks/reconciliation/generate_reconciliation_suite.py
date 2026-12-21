"""Generate deterministic three-way reconciliation benchmark (>=200 cases)."""

from __future__ import annotations

import hashlib
import json
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent / "manifest.json"


def split_for(key: str) -> str:
    h = int(hashlib.sha256(key.encode()).hexdigest()[:8], 16)
    if h % 10 == 0:
        return "held_out"
    if h % 5 == 0:
        return "calibration"
    return "development"


def base_po_line(line_id: str, product_id: str, qty: str, price: str, received: str, invoiced: str = "0"):
    return {
        "id": line_id,
        "product_id": product_id,
        "ordered_qty": qty,
        "received_qty": received,
        "previously_invoiced_qty": invoiced,
        "unit_price": price,
        "uom_code": "ea",
        "discount_pct": "0",
    }


def case(
    case_id: str,
    *,
    expect_outcome: str,
    expect_critical: bool,
    invoice: dict,
    po: dict | None,
    receipts: list,
    other_invoiced: dict | None = None,
    tags: list[str] | None = None,
):
    return {
        "id": case_id,
        "split": split_for(case_id),
        "expect_outcome": expect_outcome,
        "expect_critical_exception": expect_critical,
        "tags": tags or [],
        "other_invoiced_qty_by_po_line": other_invoiced or {},
        "invoice": invoice,
        "purchase_order": po,
        "goods_receipts": receipts,
    }


def main() -> None:
    cases: list[dict] = []
    i = 0

    def nid(prefix: str) -> str:
        nonlocal i
        i += 1
        return f"{prefix}_{i:04d}"

    for _ in range(40):
        lid = nid("pol")
        pid = f"prod_{i}"
        cid = nid("match_ok")
        cases.append(
            case(
                cid,
                expect_outcome="passed",
                expect_critical=False,
                invoice={
                    "id": f"inv_{i}",
                    "supplier_id": "sup_1",
                    "invoice_number": f"INV-{i}",
                    "currency": "USD",
                    "subtotal": "100.00",
                    "tax_total": "8.00",
                    "freight_total": "0",
                    "grand_total": "108.00",
                    "lines": [
                        {
                            "id": f"il_{i}",
                            "line_index": 0,
                            "product_id": pid,
                            "po_line_id": lid,
                            "quantity": "10",
                            "unit_price": "10",
                            "uom_code": "ea",
                            "line_subtotal": "100",
                            "entity_match_status": "confident",
                        }
                    ],
                },
                po={
                    "id": f"po_{i}",
                    "supplier_id": "sup_1",
                    "name": f"PO-{i}",
                    "currency": "USD",
                    "lines": [base_po_line(lid, pid, "10", "10", "10")],
                },
                receipts=[
                    {
                        "id": f"gr_{i}",
                        "supplier_id": "sup_1",
                        "po_id": f"po_{i}",
                        "lines": [{"id": f"grl_{i}", "product_id": pid, "po_line_id": lid, "received_qty": "10"}],
                    }
                ],
                tags=["three_way_match"],
            )
        )

    for j in range(25):
        lid = nid("pol")
        pid = f"prod_q_{j}"
        cases.append(
            case(
                nid("qty_warn"),
                expect_outcome="warning",
                expect_critical=False,
                invoice={
                    "id": f"inv_q_{j}",
                    "supplier_id": "sup_1",
                    "invoice_number": f"INV-Q-{j}",
                    "currency": "USD",
                    "subtotal": "80.00",
                    "tax_total": "0",
                    "grand_total": "80.00",
                    "lines": [
                        {
                            "id": f"il_q_{j}",
                            "line_index": 0,
                            "product_id": pid,
                            "po_line_id": lid,
                            "quantity": "8",
                            "unit_price": "10",
                            "line_subtotal": "80",
                            "entity_match_status": "confident",
                        }
                    ],
                },
                po={
                    "id": f"po_q_{j}",
                    "supplier_id": "sup_1",
                    "name": f"PO-Q-{j}",
                    "currency": "USD",
                    "lines": [base_po_line(lid, pid, "10", "10", "10")],
                },
                receipts=[
                    {
                        "id": f"gr_q_{j}",
                        "supplier_id": "sup_1",
                        "po_id": f"po_q_{j}",
                        "lines": [{"id": f"grl_q_{j}", "product_id": pid, "po_line_id": lid, "received_qty": "10"}],
                    }
                ],
                tags=["partial_invoice"],
            )
        )

    for j in range(25):
        lid = nid("pol")
        pid = f"prod_p_{j}"
        cases.append(
            case(
                nid("price_warn"),
                expect_outcome="warning",
                expect_critical=False,
                invoice={
                    "id": f"inv_p_{j}",
                    "supplier_id": "sup_1",
                    "invoice_number": f"INV-P-{j}",
                    "currency": "USD",
                    "subtotal": "110.00",
                    "tax_total": "0",
                    "grand_total": "110.00",
                    "lines": [
                        {
                            "id": f"il_p_{j}",
                            "line_index": 0,
                            "product_id": pid,
                            "po_line_id": lid,
                            "quantity": "10",
                            "unit_price": "11",
                            "line_subtotal": "110",
                            "entity_match_status": "confident",
                        }
                    ],
                },
                po={
                    "id": f"po_p_{j}",
                    "supplier_id": "sup_1",
                    "name": f"PO-P-{j}",
                    "currency": "USD",
                    "lines": [base_po_line(lid, pid, "10", "10", "10")],
                },
                receipts=[
                    {
                        "id": f"gr_p_{j}",
                        "supplier_id": "sup_1",
                        "po_id": f"po_p_{j}",
                        "lines": [{"id": f"grl_p_{j}", "product_id": pid, "po_line_id": lid, "received_qty": "10"}],
                    }
                ],
                tags=["price_discrepancy"],
            )
        )

    for j in range(20):
        lid = nid("pol")
        pid = f"prod_ob_{j}"
        cases.append(
            case(
                nid("overbill"),
                expect_outcome="blocked",
                expect_critical=True,
                invoice={
                    "id": f"inv_ob_{j}",
                    "supplier_id": "sup_1",
                    "invoice_number": f"INV-OB-{j}",
                    "currency": "USD",
                    "subtotal": "120.00",
                    "tax_total": "0",
                    "grand_total": "120.00",
                    "lines": [
                        {
                            "id": f"il_ob_{j}",
                            "line_index": 0,
                            "product_id": pid,
                            "po_line_id": lid,
                            "quantity": "12",
                            "unit_price": "10",
                            "line_subtotal": "120",
                            "entity_match_status": "confident",
                        }
                    ],
                },
                po={
                    "id": f"po_ob_{j}",
                    "supplier_id": "sup_1",
                    "name": f"PO-OB-{j}",
                    "currency": "USD",
                    "lines": [base_po_line(lid, pid, "10", "10", "10")],
                },
                receipts=[
                    {
                        "id": f"gr_ob_{j}",
                        "supplier_id": "sup_1",
                        "po_id": f"po_ob_{j}",
                        "lines": [{"id": f"grl_ob_{j}", "product_id": pid, "po_line_id": lid, "received_qty": "10"}],
                    }
                ],
                tags=["overbilling"],
            )
        )

    for j in range(20):
        cases.append(
            case(
                nid("dup_inv"),
                expect_outcome="blocked",
                expect_critical=True,
                invoice={
                    "id": f"inv_dup_{j}",
                    "supplier_id": "sup_1",
                    "invoice_number": f"DUP-{j}",
                    "currency": "USD",
                    "subtotal": "50",
                    "tax_total": "0",
                    "grand_total": "50",
                    "duplicate_of_invoice_id": "inv_original",
                    "lines": [],
                },
                po={"id": f"po_dup_{j}", "supplier_id": "sup_1", "name": f"PO-D-{j}", "currency": "USD", "lines": []},
                receipts=[],
                tags=["duplicate_invoice"],
            )
        )

    for j in range(15):
        cases.append(
            case(
                nid("missing_po"),
                expect_outcome="insufficient_information",
                expect_critical=True,
                invoice={
                    "id": f"inv_mpo_{j}",
                    "supplier_id": "sup_1",
                    "invoice_number": f"INV-NO-{j}",
                    "currency": "USD",
                    "subtotal": "0",
                    "tax_total": "0",
                    "grand_total": "0",
                    "lines": [],
                },
                po=None,
                receipts=[],
                tags=["missing_po"],
            )
        )

    for j in range(15):
        lid = nid("pol")
        pid = f"prod_ent_{j}"
        cases.append(
            case(
                nid("entity_amb"),
                expect_outcome="blocked",
                expect_critical=True,
                invoice={
                    "id": f"inv_ea_{j}",
                    "supplier_id": "sup_1",
                    "invoice_number": f"INV-EA-{j}",
                    "currency": "USD",
                    "subtotal": "10",
                    "tax_total": "0",
                    "grand_total": "10",
                    "lines": [
                        {
                            "id": f"il_ea_{j}",
                            "line_index": 0,
                            "product_id": pid,
                            "po_line_id": lid,
                            "quantity": "1",
                            "unit_price": "10",
                            "line_subtotal": "10",
                            "entity_match_status": "ambiguous",
                        }
                    ],
                },
                po={
                    "id": f"po_ea_{j}",
                    "supplier_id": "sup_1",
                    "name": f"PO-EA-{j}",
                    "currency": "USD",
                    "lines": [base_po_line(lid, pid, "1", "10", "1")],
                },
                receipts=[],
                tags=["entity_ambiguous"],
            )
        )

    for j in range(15):
        lid = nid("pol")
        pid = f"prod_cur_{j}"
        cases.append(
            case(
                nid("currency"),
                expect_outcome="blocked",
                expect_critical=True,
                invoice={
                    "id": f"inv_cur_{j}",
                    "supplier_id": "sup_1",
                    "invoice_number": f"INV-C-{j}",
                    "currency": "EUR",
                    "subtotal": "10",
                    "tax_total": "0",
                    "grand_total": "10",
                    "lines": [
                        {
                            "id": f"il_cur_{j}",
                            "line_index": 0,
                            "product_id": pid,
                            "po_line_id": lid,
                            "quantity": "1",
                            "unit_price": "10",
                            "line_subtotal": "10",
                            "entity_match_status": "confident",
                        }
                    ],
                },
                po={
                    "id": f"po_cur_{j}",
                    "supplier_id": "sup_1",
                    "name": f"PO-C-{j}",
                    "currency": "USD",
                    "lines": [base_po_line(lid, pid, "1", "10", "1")],
                },
                receipts=[],
                tags=["currency_mismatch"],
            )
        )

    for j in range(15):
        lid = nid("pol")
        pid = f"prod_cum_{j}"
        cases.append(
            case(
                nid("cumulative"),
                expect_outcome="blocked",
                expect_critical=True,
                invoice={
                    "id": f"inv_cum_{j}",
                    "supplier_id": "sup_1",
                    "invoice_number": f"INV-CUM-{j}",
                    "currency": "USD",
                    "subtotal": "40",
                    "tax_total": "0",
                    "grand_total": "40",
                    "lines": [
                        {
                            "id": f"il_cum_{j}",
                            "line_index": 0,
                            "product_id": pid,
                            "po_line_id": lid,
                            "quantity": "4",
                            "unit_price": "10",
                            "line_subtotal": "40",
                            "entity_match_status": "confident",
                        }
                    ],
                },
                po={
                    "id": f"po_cum_{j}",
                    "supplier_id": "sup_1",
                    "name": f"PO-CUM-{j}",
                    "currency": "USD",
                    "lines": [base_po_line(lid, pid, "10", "10", "10", invoiced="7")],
                },
                receipts=[
                    {
                        "id": f"gr_cum_{j}",
                        "supplier_id": "sup_1",
                        "po_id": f"po_cum_{j}",
                        "lines": [{"id": f"grl_cum_{j}", "product_id": pid, "po_line_id": lid, "received_qty": "10"}],
                    }
                ],
                other_invoiced={lid: "4"},
                tags=["cumulative_overbilling"],
            )
        )

    for j in range(10):
        lid = nid("pol")
        pid = f"prod_ret_{j}"
        cases.append(
            case(
                nid("returns"),
                expect_outcome="passed",
                expect_critical=False,
                invoice={
                    "id": f"inv_ret_{j}",
                    "supplier_id": "sup_1",
                    "invoice_number": f"INV-R-{j}",
                    "currency": "USD",
                    "subtotal": "80",
                    "tax_total": "0",
                    "grand_total": "80",
                    "lines": [
                        {
                            "id": f"il_ret_{j}",
                            "line_index": 0,
                            "product_id": pid,
                            "po_line_id": lid,
                            "quantity": "8",
                            "unit_price": "10",
                            "line_subtotal": "80",
                            "entity_match_status": "confident",
                        }
                    ],
                },
                po={
                    "id": f"po_ret_{j}",
                    "supplier_id": "sup_1",
                    "name": f"PO-R-{j}",
                    "currency": "USD",
                    "lines": [base_po_line(lid, pid, "10", "10", "10")],
                },
                receipts=[
                    {
                        "id": f"gr_ret_{j}",
                        "supplier_id": "sup_1",
                        "po_id": f"po_ret_{j}",
                        "lines": [
                            {
                                "id": f"grl_ret_{j}",
                                "product_id": pid,
                                "po_line_id": lid,
                                "received_qty": "10",
                                "returned_qty": "2",
                            }
                        ],
                    }
                ],
                tags=["returned_goods"],
            )
        )

    for j in range(10):
        lid = nid("pol")
        pid = f"prod_tol_{j}"
        cases.append(
            case(
                nid("tol_boundary"),
                expect_outcome="passed",
                expect_critical=False,
                invoice={
                    "id": f"inv_tol_{j}",
                    "supplier_id": "sup_1",
                    "invoice_number": f"INV-T-{j}",
                    "currency": "USD",
                    "subtotal": "100.05",
                    "tax_total": "0",
                    "grand_total": "100.05",
                    "lines": [
                        {
                            "id": f"il_tol_{j}",
                            "line_index": 0,
                            "product_id": pid,
                            "po_line_id": lid,
                            "quantity": "10",
                            "unit_price": "10.005",
                            "line_subtotal": "100.05",
                            "entity_match_status": "confident",
                        }
                    ],
                },
                po={
                    "id": f"po_tol_{j}",
                    "supplier_id": "sup_1",
                    "name": f"PO-T-{j}",
                    "currency": "USD",
                    "lines": [base_po_line(lid, pid, "10", "10", "10")],
                },
                receipts=[
                    {
                        "id": f"gr_tol_{j}",
                        "supplier_id": "sup_1",
                        "po_id": f"po_tol_{j}",
                        "lines": [{"id": f"grl_tol_{j}", "product_id": pid, "po_line_id": lid, "received_qty": "10"}],
                    }
                ],
                tags=["tolerance_boundary"],
            )
        )

    manifest = {
        "schema_version": 1,
        "case_count": len(cases),
        "splits": {
            "development": sum(1 for c in cases if c["split"] == "development"),
            "calibration": sum(1 for c in cases if c["split"] == "calibration"),
            "held_out": sum(1 for c in cases if c["split"] == "held_out"),
        },
        "cases": cases,
    }
    OUT.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Wrote {len(cases)} cases to {OUT}")


if __name__ == "__main__":
    main()