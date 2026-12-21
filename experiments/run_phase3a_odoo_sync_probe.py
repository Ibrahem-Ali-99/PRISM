"""Probe read-only Odoo catalog sync (no DB writes)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps" / "api" / "src"))

from prism_api.services.odoo_client import OdooClient

OUT = Path(__file__).resolve().parent / "output" / "phase3a_odoo_sync.json"


def main() -> None:
    report: dict = {"read_only": True}
    try:
        client = OdooClient.from_settings()
        client.connect()
        report["auth_uid"] = client.uid
        partners = client.search_read(
            "res.partner", [["supplier_rank", ">", 0]], ["name", "supplier_rank", "ref"], limit=50
        )
        products = client.search_read(
            "product.product", [], ["name", "default_code", "barcode", "type"], limit=50
        )
        uoms = client.search_read("uom.uom", [], ["name"], limit=20)
        report["counts"] = {
            "suppliers_sampled": len(partners),
            "products_sampled": len(products),
            "uoms_sampled": len(uoms),
        }
        report["sample_suppliers"] = [{"name": p.get("name"), "ext": client.external_id("res.partner", p["id"])} for p in partners[:5]]
        report["status"] = "ok"
    except Exception as exc:  # noqa: BLE001
        report["status"] = "unavailable"
        report["error"] = repr(exc)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()