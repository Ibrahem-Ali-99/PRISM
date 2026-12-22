"""Phase 9 catalog from fresh holdout manifest only."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MANIFEST = ROOT / "phase9_fresh" / "manifest.json"
OUT = ROOT / "phase9_fresh" / "matching_manifest.json"
TENANT = "tenant_benchmark"


def main() -> None:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    suppliers: dict[str, dict] = {}
    products: dict[str, dict] = {}

    for doc in manifest["documents"]:
        gt = doc["ground_truth"]
        vendor = gt["vendor"]
        if vendor not in suppliers:
            sid = f"sup_p9_{hashlib.sha256(vendor.encode()).hexdigest()[:8]}"
            suppliers[vendor] = {
                "id": sid,
                "tenant_id": TENANT,
                "name": vendor,
                "aliases": [vendor.replace("P9 ", ""), f"{vendor.split()[1]} Ltd"],
            }
        sid = suppliers[vendor]["id"]
        for row in gt.get("line_items") or []:
            sku = row["sku"]
            if sku in products:
                continue
            pid = f"prd_p9_{hashlib.sha256(sku.encode()).hexdigest()[:10]}"
            products[sku] = {
                "id": pid,
                "tenant_id": TENANT,
                "name": row.get("description", sku)[:80],
                "sku": sku,
                "supplier_ids": [sid],
                "supplier_skus": {sid: sku},
                "aliases": [],
            }

    payload = {
        "schema_version": 1,
        "tenant_id": TENANT,
        "catalog": {"suppliers": list(suppliers.values()), "products": list(products.values())},
        "note": "Phase 9 fresh holdout catalog",
    }
    OUT.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"suppliers={len(suppliers)} products={len(products)}")


if __name__ == "__main__":
    main()