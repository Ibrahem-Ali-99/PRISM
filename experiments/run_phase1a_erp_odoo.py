"""Phase 1A Odoo Community ERP feasibility probe (XML-RPC, synthetic DB)."""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import time
import xmlrpc.client
from pathlib import Path

OUTPUT = Path(__file__).resolve().parent / "output"
COMPOSE_DIR = Path(__file__).resolve().parents[1] / "docker" / "odoo"
ODOO_URL = os.environ.get("PRISM_ODOO_URL", "http://127.0.0.1:8069")
DB_NAME = os.environ.get("PRISM_ODOO_DB", "prism_phase1a")
ADMIN_PASSWORD = os.environ.get("PRISM_ODOO_ADMIN_PASSWORD", "admin")
MASTER_PASSWORD = os.environ.get("PRISM_ODOO_MASTER_PASSWORD", "prism_phase1a_admin_change_me")


def _port_open(host: str, port: int, timeout: float = 2.0) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def docker_compose_up() -> dict:
    if _port_open("127.0.0.1", 8069):
        return {"action": "skip", "reason": "port_8069_already_open"}
    cmd = ["docker", "compose", "-f", str(COMPOSE_DIR / "docker-compose.yml"), "up", "-d"]
    proc = subprocess.run(cmd, capture_output=True, text=True, cwd=COMPOSE_DIR)
    return {
        "action": "up",
        "returncode": proc.returncode,
        "stdout": proc.stdout[-2000:],
        "stderr": proc.stderr[-2000:],
    }


def wait_for_odoo(timeout_sec: int = 300) -> dict:
    started = time.time()
    last_error = None
    while time.time() - started < timeout_sec:
        try:
            common = xmlrpc.client.ServerProxy(f"{ODOO_URL}/xmlrpc/2/common")
            version = common.version()
            return {"ready": True, "version": version, "wait_sec": round(time.time() - started, 1)}
        except Exception as exc:  # noqa: BLE001
            last_error = repr(exc)
            time.sleep(5)
    return {"ready": False, "error": last_error, "wait_sec": timeout_sec}


def ensure_database() -> dict:
    db = xmlrpc.client.ServerProxy(f"{ODOO_URL}/xmlrpc/2/db")
    existing = db.list()
    if DB_NAME in existing:
        return {"created": False, "databases": existing, "note": "database_present"}
    return {
        "created": False,
        "databases": existing,
        "note": (
            "Database missing; create via `docker compose exec odoo odoo -d "
            f"{DB_NAME} -i base,purchase,stock,account --stop-after-init`"
        ),
    }


def authenticate() -> tuple[int, xmlrpc.client.ServerProxy]:
    common = xmlrpc.client.ServerProxy(f"{ODOO_URL}/xmlrpc/2/common")
    uid = common.authenticate(DB_NAME, "admin", ADMIN_PASSWORD, {})
    if not uid:
        raise RuntimeError("authentication_failed")
    models = xmlrpc.client.ServerProxy(f"{ODOO_URL}/xmlrpc/2/object")
    return uid, models


def probe_models(uid: int, models: xmlrpc.client.ServerProxy) -> dict:
    """Verify read access to purchase-related models (may be empty before seeding)."""
    checks: dict[str, dict] = {}
    model_names = [
        "res.partner",
        "product.product",
        "purchase.order",
        "stock.picking",
        "account.move",
    ]
    for name in model_names:
        try:
            count = models.execute_kw(
                DB_NAME,
                uid,
                ADMIN_PASSWORD,
                name,
                "search_count",
                [[]],
            )
            checks[name] = {"ok": True, "count": count}
        except Exception as exc:  # noqa: BLE001
            checks[name] = {"ok": False, "error": repr(exc)}
    return checks


def seed_synthetic_master_data(uid: int, models: xmlrpc.client.ServerProxy) -> dict:
    """Create minimal supplier + product + PO for read-path verification."""
    partner_ids = models.execute_kw(
        DB_NAME,
        uid,
        ADMIN_PASSWORD,
        "res.partner",
        "search",
        [[["name", "=", "Acme Supplies LLC"]]],
        {"limit": 1},
    )
    if partner_ids:
        partner_id = partner_ids[0]
    else:
        partner_id = models.execute_kw(
            DB_NAME,
            uid,
            ADMIN_PASSWORD,
            "res.partner",
            "create",
            [{"name": "Acme Supplies LLC", "supplier_rank": 1}],
        )

    product_ids = models.execute_kw(
        DB_NAME,
        uid,
        ADMIN_PASSWORD,
        "product.product",
        "search",
        [[["default_code", "=", "WIDGET-A"]]],
        {"limit": 1},
    )
    if product_ids:
        product_id = product_ids[0]
    else:
        template_id = models.execute_kw(
            DB_NAME,
            uid,
            ADMIN_PASSWORD,
            "product.template",
            "create",
            [{"name": "Widget A", "default_code": "WIDGET-A", "type": "consu"}],
        )
        product_id = models.execute_kw(
            DB_NAME,
            uid,
            ADMIN_PASSWORD,
            "product.product",
            "search",
            [[["product_tmpl_id", "=", template_id]]],
            {"limit": 1},
        )[0]

    po_ids = models.execute_kw(
        DB_NAME,
        uid,
        ADMIN_PASSWORD,
        "purchase.order",
        "search",
        [[["name", "=", "PO-PHASE1A-001"]]],
        {"limit": 1},
    )
    if po_ids:
        po_id = po_ids[0]
    else:
        po_id = models.execute_kw(
            DB_NAME,
            uid,
            ADMIN_PASSWORD,
            "purchase.order",
            "create",
            [
                {
                    "name": "PO-PHASE1A-001",
                    "partner_id": partner_id,
                    "order_line": [
                        (0, 0, {"product_id": product_id, "product_qty": 10, "price_unit": 12.5}),
                    ],
                }
            ],
        )

    models.execute_kw(
        DB_NAME,
        uid,
        ADMIN_PASSWORD,
        "purchase.order",
        "button_confirm",
        [[po_id]],
    )
    picking_ids = models.execute_kw(
        DB_NAME,
        uid,
        ADMIN_PASSWORD,
        "stock.picking",
        "search",
        [[["purchase_id", "=", po_id]]],
    )
    return {
        "partner_id": partner_id,
        "product_id": product_id,
        "purchase_order_id": po_id,
        "goods_receipt_picking_ids": picking_ids,
    }


def probe_draft_vendor_bill(uid: int, models: xmlrpc.client.ServerProxy, partner_id: int) -> dict:
    """Attempt draft vendor bill create — expects failure without vendor/product setup."""
    try:
        bill_id = models.execute_kw(
            DB_NAME,
            uid,
            ADMIN_PASSWORD,
            "account.move",
            "create",
            [
                {
                    "move_type": "in_invoice",
                    "partner_id": partner_id,
                    "invoice_line_ids": [
                        (0, 0, {"name": "Synthetic line", "quantity": 1, "price_unit": 10}),
                    ],
                }
            ],
        )
        return {"ok": True, "bill_id": bill_id}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": repr(exc)}


def probe_api_key_auth() -> dict:
    """Odoo 14+ supports API keys on user; verify whether rpc.login exists on this build."""
    common = xmlrpc.client.ServerProxy(f"{ODOO_URL}/xmlrpc/2/common")
    has_login = hasattr(common, "login")
    return {
        "xmlrpc_common_login_present": has_login,
        "note": (
            "Use per-user API keys and least-privilege groups in production; "
            "full auth test deferred to Phase 1B."
        ),
    }


def main() -> None:
    OUTPUT.mkdir(parents=True, exist_ok=True)
    report: dict = {"odoo_url": ODOO_URL, "database_name": DB_NAME}

    report["docker"] = docker_compose_up()
    report["wait"] = wait_for_odoo()
    if not report["wait"].get("ready"):
        out = OUTPUT / "erp_odoo_results.json"
        out.write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(json.dumps(report, indent=2))
        sys.exit(1)

    try:
        report["database"] = ensure_database()
        uid, models = authenticate()
        report["auth"] = {"uid": uid}
        report["seed"] = seed_synthetic_master_data(uid, models)
        report["model_probe"] = probe_models(uid, models)
        report["draft_vendor_bill"] = probe_draft_vendor_bill(
            uid, models, report["seed"]["partner_id"]
        )
        report["api_auth"] = probe_api_key_auth()
        report["status"] = "completed"
    except Exception as exc:  # noqa: BLE001
        report["status"] = "failed"
        report["error"] = repr(exc)

    out = OUTPUT / "erp_odoo_results.json"
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()