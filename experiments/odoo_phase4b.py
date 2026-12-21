"""Odoo helpers — fresh PO + partial receipt for Phase 4B integration."""

from __future__ import annotations

import os
import time
import xmlrpc.client

ODOO_URL = os.environ.get("ODOO_URL", "http://127.0.0.1:8069")
DB_NAME = os.environ.get("ODOO_DB", "prism_phase1a")
ADMIN_PASSWORD = os.environ.get("ODOO_PASSWORD", "admin")


def _models(uid: int) -> xmlrpc.client.ServerProxy:
    return xmlrpc.client.ServerProxy(f"{ODOO_URL}/xmlrpc/2/object")


def ensure_odoo_messaging(models, uid: int) -> None:
    models.execute_kw(
        DB_NAME,
        uid,
        ADMIN_PASSWORD,
        "res.company",
        "write",
        [[1], {"email": "prism@localhost"}],
    )
    models.execute_kw(
        DB_NAME,
        uid,
        ADMIN_PASSWORD,
        "res.partner",
        "write",
        [[1], {"email": "prism@localhost"}],
    )
    for login in ("admin", "prism_integration"):
        user_ids = models.execute_kw(
            DB_NAME,
            uid,
            ADMIN_PASSWORD,
            "res.users",
            "search",
            [[["login", "=", login]]],
        )
        if user_ids:
            models.execute_kw(
                DB_NAME,
                uid,
                ADMIN_PASSWORD,
                "res.users",
                "write",
                [[user_ids[0]], {"email": f"{login}@localhost"}],
            )


def authenticate_admin() -> tuple[int, xmlrpc.client.ServerProxy]:
    common = xmlrpc.client.ServerProxy(f"{ODOO_URL}/xmlrpc/2/common")
    uid = common.authenticate(DB_NAME, "admin", ADMIN_PASSWORD, {})
    if not uid:
        raise RuntimeError("odoo_admin_auth_failed")
    return int(uid), _models(int(uid))


def _ensure_product(models, uid: int, *, code: str, name: str) -> int:
    found = models.execute_kw(
        DB_NAME, uid, ADMIN_PASSWORD, "product.product", "search", [[["default_code", "=", code]]], {"limit": 1}
    )
    if found:
        return int(found[0])
    tmpl = models.execute_kw(
        DB_NAME,
        uid,
        ADMIN_PASSWORD,
        "product.template",
        "create",
        [{"name": name, "default_code": code, "type": "consu", "purchase_ok": True}],
    )
    return int(
        models.execute_kw(
            DB_NAME,
            uid,
            ADMIN_PASSWORD,
            "product.product",
            "search",
            [[["product_tmpl_id", "=", tmpl]]],
            {"limit": 1},
        )[0]
    )


def count_draft_vendor_bills(models, uid: int) -> int:
    return int(
        models.execute_kw(
            DB_NAME,
            uid,
            ADMIN_PASSWORD,
            "account.move",
            "search_count",
            [[["move_type", "=", "in_invoice"], ["state", "=", "draft"]]],
        )
    )


def create_fresh_po_with_partial_receipt(models, uid: int) -> dict:
    ensure_odoo_messaging(models, uid)
    """New PO with two lines; line1 fully received, line2 partial (2 of 4)."""
    partner_ids = models.execute_kw(
        DB_NAME, uid, ADMIN_PASSWORD, "res.partner", "search", [[["name", "=", "Acme Supplies LLC"]]], {"limit": 1}
    )
    if not partner_ids:
        raise RuntimeError("supplier_acme_missing")
    partner_id = int(partner_ids[0])
    p1 = _ensure_product(models, uid, code="WIDGET-A", name="Widget A")
    p2 = _ensure_product(models, uid, code="WIDGET-B", name="Widget B")
    po_ref = f"PO-PHASE4B-{int(time.time())}"
    po_id = int(
        models.execute_kw(
            DB_NAME,
            uid,
            ADMIN_PASSWORD,
            "purchase.order",
            "create",
            [
                {
                    "partner_id": partner_id,
                    "origin": po_ref,
                    "order_line": [
                        (0, 0, {"product_id": p1, "product_qty": 10, "price_unit": 12.5}),
                        (0, 0, {"product_id": p2, "product_qty": 4, "price_unit": 25.0}),
                    ],
                }
            ],
        )
    )
    models.execute_kw(DB_NAME, uid, ADMIN_PASSWORD, "purchase.order", "button_confirm", [[po_id]])
    po_name = models.execute_kw(
        DB_NAME, uid, ADMIN_PASSWORD, "purchase.order", "read", [[po_id]], {"fields": ["name"]}
    )[0]["name"]
    picking_ids = models.execute_kw(
        DB_NAME, uid, ADMIN_PASSWORD, "stock.picking", "search", [[["purchase_id", "=", po_id]]]
    )
    if not picking_ids:
        raise RuntimeError("no_incoming_picking")
    picking_id = int(picking_ids[0])
    move_ids = models.execute_kw(
        DB_NAME, uid, ADMIN_PASSWORD, "stock.move", "search", [[["picking_id", "=", picking_id]]]
    )
    moves = models.execute_kw(
        DB_NAME,
        uid,
        ADMIN_PASSWORD,
        "stock.move",
        "read",
        [move_ids],
        {"fields": ["id", "product_id", "product_uom_qty"]},
    )
    by_product = {int(m["product_id"][0]): m for m in moves}
    # Full receive line 1
    m1 = by_product[p1]
    models.execute_kw(
        DB_NAME, uid, ADMIN_PASSWORD, "stock.move", "write", [[m1["id"]], {"quantity": m1["product_uom_qty"]}]
    )
    # Partial receive line 2 (2 units)
    m2 = by_product[p2]
    models.execute_kw(DB_NAME, uid, ADMIN_PASSWORD, "stock.move", "write", [[m2["id"]], {"quantity": 2.0}])
    validate_action = models.execute_kw(
        DB_NAME, uid, ADMIN_PASSWORD, "stock.picking", "button_validate", [[picking_id]]
    )
    if isinstance(validate_action, dict) and validate_action.get("res_model") == "stock.backorder.confirmation":
        ctx = validate_action.get("context") or {}
        wiz_id = models.execute_kw(
            DB_NAME,
            uid,
            ADMIN_PASSWORD,
            "stock.backorder.confirmation",
            "create",
            [{"pick_ids": [(6, 0, [picking_id])]}],
            {"context": ctx},
        )
        models.execute_kw(
            DB_NAME,
            uid,
            ADMIN_PASSWORD,
            "stock.backorder.confirmation",
            "process",
            [[wiz_id]],
            {"context": ctx},
        )
    elif isinstance(validate_action, bool) and validate_action:
        pass
    pols = models.execute_kw(
        DB_NAME,
        uid,
        ADMIN_PASSWORD,
        "purchase.order.line",
        "search_read",
        [[["order_id", "=", po_id]]],
        {"fields": ["id", "product_id", "product_qty", "qty_received", "qty_invoiced", "price_unit"]},
    )
    return {
        "po_id": po_id,
        "po_name": po_name,
        "po_origin": po_ref,
        "partner_id": partner_id,
        "product_ids": {"WIDGET-A": p1, "WIDGET-B": p2},
        "picking_id": picking_id,
        "order_lines": pols,
        "invoice_expectation": {
            "line_count": 2,
            "subtotal": str(10 * 12.5 + 2 * 25.0),
        },
    }