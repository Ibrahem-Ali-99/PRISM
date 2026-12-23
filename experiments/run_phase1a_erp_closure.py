"""Phase 1A ERP closure: goods receipt qty, PO-linked vendor bill, integration user."""

from __future__ import annotations

import json
import xmlrpc.client
from run_phase1a_erp_odoo import (  # noqa: E402 — experiment script
    ADMIN_PASSWORD,
    DB_NAME,
    ODOO_URL,
    OUTPUT,
    authenticate,
    ensure_database,
    seed_synthetic_master_data,
    wait_for_odoo,
)

INTEGRATION_LOGIN = "prism_integration"
INTEGRATION_PASSWORD = "prism_integration_dev_only"


def validate_goods_receipt(uid: int, models: xmlrpc.client.ServerProxy, picking_id: int) -> dict:
    state = models.execute_kw(
        DB_NAME,
        uid,
        ADMIN_PASSWORD,
        "stock.picking",
        "read",
        [[picking_id]],
        {"fields": ["state", "name"]},
    )[0]
    if state["state"] == "done":
        move_ids = models.execute_kw(
            DB_NAME,
            uid,
            ADMIN_PASSWORD,
            "stock.move",
            "search",
            [[["picking_id", "=", picking_id]]],
        )
        done_moves = models.execute_kw(
            DB_NAME,
            uid,
            ADMIN_PASSWORD,
            "stock.move",
            "read",
            [move_ids],
            {"fields": ["quantity", "product_uom_qty", "state"]},
        )
        return {
            "picking_id": picking_id,
            "picking_name": state["name"],
            "picking_state": state["state"],
            "moves": done_moves,
            "received_ok": all(m["quantity"] == m["product_uom_qty"] for m in done_moves),
            "note": "already_validated",
        }

    move_ids = models.execute_kw(
        DB_NAME,
        uid,
        ADMIN_PASSWORD,
        "stock.move",
        "search",
        [[["picking_id", "=", picking_id]]],
    )
    for move_id in move_ids:
        move = models.execute_kw(
            DB_NAME,
            uid,
            ADMIN_PASSWORD,
            "stock.move",
            "read",
            [[move_id]],
            {"fields": ["product_uom_qty"]},
        )[0]
        qty = move["product_uom_qty"]
        models.execute_kw(
            DB_NAME,
            uid,
            ADMIN_PASSWORD,
            "stock.move",
            "write",
            [[move_id], {"quantity": qty}],
        )

    models.execute_kw(
        DB_NAME,
        uid,
        ADMIN_PASSWORD,
        "stock.picking",
        "button_validate",
        [[picking_id]],
    )
    picking = models.execute_kw(
        DB_NAME,
        uid,
        ADMIN_PASSWORD,
        "stock.picking",
        "read",
        [[picking_id]],
        {"fields": ["state", "name"]},
    )[0]
    done_moves = models.execute_kw(
        DB_NAME,
        uid,
        ADMIN_PASSWORD,
        "stock.move",
        "read",
        [move_ids],
        {"fields": ["quantity", "product_uom_qty", "state"]},
    )
    return {
        "picking_id": picking_id,
        "picking_name": picking["name"],
        "picking_state": picking["state"],
        "moves": done_moves,
        "received_ok": picking["state"] == "done"
        and all(m["quantity"] == m["product_uom_qty"] for m in done_moves),
    }


def draft_vendor_bill_from_po(uid: int, models: xmlrpc.client.ServerProxy, po_id: int) -> dict:
    po_before = models.execute_kw(
        DB_NAME,
        uid,
        ADMIN_PASSWORD,
        "purchase.order",
        "read",
        [[po_id]],
        {"fields": ["invoice_ids", "name"]},
    )[0]
    existing = po_before.get("invoice_ids") or []
    if not existing:
        models.execute_kw(
            DB_NAME,
            uid,
            ADMIN_PASSWORD,
            "purchase.order",
            "action_create_invoice",
            [[po_id]],
        )
    po_after = models.execute_kw(
        DB_NAME,
        uid,
        ADMIN_PASSWORD,
        "purchase.order",
        "read",
        [[po_id]],
        {"fields": ["name", "invoice_ids"]},
    )[0]
    bill_id = (po_after.get("invoice_ids") or [None])[-1]
    if not bill_id:
        return {"error": "no_vendor_bill_created", "purchase_order": po_before["name"]}
    bill = models.execute_kw(
        DB_NAME,
        uid,
        ADMIN_PASSWORD,
        "account.move",
        "read",
        [[bill_id]],
        {"fields": ["id", "state", "move_type", "invoice_origin", "partner_id"]},
    )[0]
    return {
        "purchase_order": po_after["name"],
        "bill": bill,
        "linked_to_po": bill_id in (po_after.get("invoice_ids") or []),
    }


def ensure_integration_user(uid: int, models: xmlrpc.client.ServerProxy) -> dict:
    group_xmlids = [
        "base.group_user",
        "purchase.group_purchase_user",
        "stock.group_stock_user",
    ]
    group_ids = []
    for xmlid in group_xmlids:
        module, name = xmlid.split(".", 1)
        res = models.execute_kw(
            DB_NAME,
            uid,
            ADMIN_PASSWORD,
            "ir.model.data",
            "check_object_reference",
            [module, name],
        )
        group_ids.append(res[1])

    existing = models.execute_kw(
        DB_NAME,
        uid,
        ADMIN_PASSWORD,
        "res.users",
        "search",
        [[["login", "=", INTEGRATION_LOGIN]]],
        {"limit": 1},
    )
    if existing:
        user_id = existing[0]
        models.execute_kw(
            DB_NAME,
            uid,
            ADMIN_PASSWORD,
            "res.users",
            "write",
            [[user_id], {"groups_id": [(6, 0, group_ids)]}],
        )
    else:
        user_id = models.execute_kw(
            DB_NAME,
            uid,
            ADMIN_PASSWORD,
            "res.users",
            "create",
            [
                {
                    "name": "PRISM Integration",
                    "login": INTEGRATION_LOGIN,
                    "email": f"{INTEGRATION_LOGIN}@localhost",
                    "password": INTEGRATION_PASSWORD,
                    "groups_id": [(6, 0, group_ids)],
                }
            ],
        )

    return {"user_id": user_id, "login": INTEGRATION_LOGIN, "group_ids": group_ids}


def verify_integration_permissions(user_id: int, po_id: int) -> dict:
    common = xmlrpc.client.ServerProxy(f"{ODOO_URL}/xmlrpc/2/common")
    iuid = common.authenticate(DB_NAME, INTEGRATION_LOGIN, INTEGRATION_PASSWORD, {})
    models = xmlrpc.client.ServerProxy(f"{ODOO_URL}/xmlrpc/2/object")
    checks: dict = {"uid": iuid}
    try:
        po = models.execute_kw(
            DB_NAME,
            iuid,
            INTEGRATION_PASSWORD,
            "purchase.order",
            "read",
            [[po_id]],
            {"fields": ["name"]},
        )
        checks["can_read_po"] = bool(po)
    except Exception as exc:  # noqa: BLE001
        checks["can_read_po"] = False
        checks["read_po_error"] = repr(exc)

    try:
        models.execute_kw(
            DB_NAME,
            iuid,
            INTEGRATION_PASSWORD,
            "res.users",
            "create",
            [{"name": "Should Fail", "login": "should-fail@example.com"}],
        )
        checks["can_create_users"] = True
    except Exception as exc:  # noqa: BLE001
        checks["can_create_users"] = False
        checks["create_users_error"] = repr(exc)

    bill_ids = models.execute_kw(
        DB_NAME,
        iuid,
        INTEGRATION_PASSWORD,
        "account.move",
        "search",
        [[["move_type", "=", "in_invoice"], ["state", "=", "draft"]]],
        {"limit": 1},
    )
    checks["can_post_bill"] = False
    if bill_ids:
        try:
            models.execute_kw(
                DB_NAME,
                iuid,
                INTEGRATION_PASSWORD,
                "account.move",
                "action_post",
                [bill_ids],
            )
            checks["can_post_bill"] = True
        except Exception as exc:  # noqa: BLE001
            checks["can_post_bill"] = False
            checks["post_bill_error"] = repr(exc)

    checks["can_register_payment"] = False
    try:
        models.execute_kw(
            DB_NAME,
            iuid,
            INTEGRATION_PASSWORD,
            "account.payment",
            "check_access_rights",
            ["create"],
            {"raise_exception": True},
        )
        models.execute_kw(
            DB_NAME,
            iuid,
            INTEGRATION_PASSWORD,
            "account.payment",
            "create",
            [{"payment_type": "outbound", "amount": 1.0}],
        )
        checks["can_register_payment"] = True
    except Exception as exc:  # noqa: BLE001
        checks["can_register_payment"] = False
        checks["register_payment_error"] = repr(exc)

    checks["can_post_bill_access"] = False
    try:
        models.execute_kw(
            DB_NAME,
            iuid,
            INTEGRATION_PASSWORD,
            "account.move",
            "check_access_rights",
            ["write"],
            {"raise_exception": True},
        )
        checks["can_post_bill_access"] = True
    except Exception as exc:  # noqa: BLE001
        checks["can_post_bill_access"] = False
        checks["post_bill_access_error"] = repr(exc)

    return checks


def main() -> None:
    OUTPUT.mkdir(parents=True, exist_ok=True)
    if not wait_for_odoo().get("ready"):
        raise SystemExit("odoo_not_ready")
    ensure_database()
    uid, models = authenticate()
    seed = seed_synthetic_master_data(uid, models)
    picking_id = seed["goods_receipt_picking_ids"][0]
    report = {
        "goods_receipt": validate_goods_receipt(uid, models, picking_id),
        "po_linked_vendor_bill": draft_vendor_bill_from_po(uid, models, seed["purchase_order_id"]),
        "integration_user": ensure_integration_user(uid, models),
        "integration_permissions": verify_integration_permissions(uid, seed["purchase_order_id"]),
    }
    out = OUTPUT / "erp_odoo_closure.json"
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()