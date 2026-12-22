"""Build Phase 8 matching catalog from independent suite manifest (no prediction oracles)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MANIFEST = ROOT / "phase8_independent" / "manifest.json"
OUT = ROOT / "phase8_independent" / "matching_manifest.json"
TENANT = "tenant_benchmark"


def main() -> None:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    suppliers: dict[str, dict] = {}
    products: dict[str, dict] = {}

    for doc in manifest["documents"]:
        gt = doc["ground_truth"]
        vendor = gt["vendor"]
        if vendor not in suppliers:
            sid = f"sup_p8_{hashlib.sha256(vendor.encode()).hexdigest()[:8]}"
            short = vendor.replace("P8 ", "")
            suppliers[vendor] = {
                "id": sid,
                "tenant_id": TENANT,
                "name": vendor,
                "aliases": [short, f"{short} Ltd"],
            }
        sid = suppliers[vendor]["id"]
        for row in gt.get("line_items") or []:
            sku = row["sku"]
            if sku in products:
                continue
            pid = f"prd_p8_{hashlib.sha256(sku.encode()).hexdigest()[:10]}"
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
        "catalog": {
            "suppliers": list(suppliers.values()),
            "products": list(products.values()),
        },
        "note": "Phase 8 final independent catalog — generated from suite manifest only.",
    }
    OUT.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"suppliers={len(suppliers)} products={len(products)} -> {OUT}")


if __name__ == "__main__":
    main()