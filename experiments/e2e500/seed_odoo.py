"""Create suppliers, products, taxes, purchase orders and receipts in a temporary Odoo 18.

Usage: python seed_odoo.py <cohort_dir>
Needs PRISM_ODOO_URL and PRISM_ODOO_DB. Refuses any Odoo that is not on the temporary port.
"""

from __future__ import annotations

import json
import sys
import time
import xmlrpc.client
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "experiments"))
from run_phase1a_erp_closure import ensure_integration_user  # noqa: E402
from run_phase1a_erp_odoo import DB_NAME, ODOO_URL, authenticate, wait_for_odoo  # noqa: E402
from odoo_phase4b import ensure_odoo_messaging  # noqa: E402

assert ODOO_URL.endswith(":8599"), "only the temporary Odoo may be seeded"


def main(cohort: Path) -> None:
    truth = json.loads((cohort / "truth.json").read_text(encoding="utf-8"))
    started = time.time()
    wait_for_odoo()
    uid, models = authenticate()

    def kw(model: str, method: str, args: list, context: dict | None = None, **kwargs):
        if context:
            kwargs["context"] = context
        return models.execute_kw(DB_NAME, uid, "admin", model, method, args, kwargs)

    ensure_integration_user(uid, models)
    ensure_odoo_messaging(models, uid)  # Odoo needs a sender email to note on a bill
    taxes = {}
    for rate in ("5", "8.25", "20"):
        taxes[rate] = kw(
            "account.tax", "create",
            [{"name": f"Validation purchase {rate}%", "amount": float(rate), "amount_type": "percent",
              "type_tax_use": "purchase"}],
        )
    partners, products = {}, {}
    for supplier in truth["suppliers"]:
        partners[supplier["code"]] = kw("res.partner", "create", [{"name": supplier["name"], "supplier_rank": 1}])
        for item in supplier["products"]:
            template = kw(
                "product.template", "create",
                [{"name": item["name"], "default_code": item["sku"], "type": "consu", "purchase_ok": True,
                  "supplier_taxes_id": [(6, 0, [])]}],
            )
            products[item["sku"]] = kw("product.product", "search", [[["product_tmpl_id", "=", template]]])[0]

    orders = [i for i in truth["invoices"] if i["kind"] != "duplicate_invoice"]
    for number, inv in enumerate(orders, start=1):
        tax = [(6, 0, [taxes[inv["tax_rate"]]] if inv["tax_rate"] in taxes else [])]
        po_id = kw(
            "purchase.order", "create",
            [{
                "name": inv["po_reference"],
                "partner_id": partners[inv["supplier_code"]],
                "order_line": [
                    (0, 0, {"product_id": products[ln["sku"]], "product_qty": ln["ordered"],
                            "price_unit": float(ln["po_price"]), "taxes_id": tax})
                    for ln in inv["lines"]
                ],
            }],
        )
        kw("purchase.order", "button_confirm", [[po_id]])
        picking = kw("stock.picking", "search", [[["purchase_id", "=", po_id]]])[0]
        moves = kw("stock.move", "search_read", [[["picking_id", "=", picking]]], fields=["product_id"])
        received = {products[ln["sku"]]: ln["received"] for ln in inv["lines"]}
        for move in moves:
            kw("stock.move", "write", [[move["id"]], {"quantity": received[move["product_id"][0]], "picked": True}])
        action = kw("stock.picking", "button_validate", [[picking]])
        if isinstance(action, dict) and action.get("res_model") == "stock.backorder.confirmation":
            context = action.get("context") or {}
            wizard = kw("stock.backorder.confirmation", "create", [{"pick_ids": [(6, 0, [picking])]}], context)
            kw("stock.backorder.confirmation", "process", [[wizard]], context)
        if number % 50 == 0:
            print(f"  {number}/{len(orders)} purchase orders received ({time.time() - started:.0f}s)", flush=True)

    # Check what Odoo actually holds against the plan before anything is processed.
    rows = kw("purchase.order.line", "search_read", [[["order_id.name", "like", f"PO-{truth['tag']}-"]]],
              fields=["order_id", "product_id", "product_qty", "qty_received", "price_unit"])
    held = {(r["order_id"][1].split()[0], r["product_id"][0]): r for r in rows}
    wrong = [
        (inv["id"], ln["sku"])
        for inv in orders
        for ln in inv["lines"]
        if (row := held.get((inv["po_reference"], products[ln["sku"]]))) is None
        or row["qty_received"] != ln["received"]
        or row["product_qty"] != ln["ordered"]
        or abs(row["price_unit"] - float(ln["po_price"])) > 0.001
    ]
    assert not wrong, f"Odoo differs from the plan: {wrong[:5]}"
    print(f"seeded {len(orders)} orders, {len(rows)} lines, verified against the plan in {time.time() - started:.0f}s")


if __name__ == "__main__":
    try:
        main(Path(sys.argv[1]))
    except xmlrpc.client.Fault as fault:
        raise SystemExit(fault.faultString[-1500:]) from fault
