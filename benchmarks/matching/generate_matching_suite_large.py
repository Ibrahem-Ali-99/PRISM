"""Large reproducible catalog-matching benchmark (>=1000 products, >=300 queries)."""

from __future__ import annotations

import hashlib
import json
import random
from pathlib import Path

OUT = Path(__file__).resolve().parent / "manifest.json"
SEED = 42
RNG = random.Random(SEED)
TENANT = "tenant_benchmark"
NUM_PRODUCTS = 1000
NUM_SUPPLIERS = 24

SUPPLIER_NAMES = [
    "Acme Supplies LLC",
    "Northwind Industrial",
    "Contoso Parts Co",
    "Tailspin Components",
    "Fabrikam Logistics",
]


def _split(case_key: str) -> str:
    bucket = int(hashlib.sha256(case_key.encode()).hexdigest(), 16) % 10
    if bucket == 9:
        return "held_out"
    if bucket == 8:
        return "calibration"
    return "development"


def _ocr(s: str) -> str:
    table = str.maketrans({"0": "O", "1": "l", "5": "S", "8": "B", "-": " ", "o": "0"})
    if RNG.random() < 0.5:
        return s.translate(table)
    return s.replace("-", "")


def main() -> None:
    suppliers = []
    for i in range(NUM_SUPPLIERS):
        base = SUPPLIER_NAMES[i % len(SUPPLIER_NAMES)]
        name = f"{base} #{i}"
        sid = f"sup_{i:03d}"
        aliases = []
        if i % 3 == 0:
            aliases.append(name.replace(" LLC", " LLC."))
        if i % 5 == 0:
            aliases.append(name.replace("o", "0"))
        suppliers.append(
            {
                "id": sid,
                "tenant_id": TENANT,
                "name": name,
                "aliases": aliases,
            }
        )

    products = []
    for i in range(NUM_PRODUCTS):
        family = i // 5
        variant = i % 5
        sid = suppliers[i % NUM_SUPPLIERS]["id"]
        voltage = ("12V", "24V", "48V")[variant % 3]
        sku = f"SKU-{family:04d}-{variant}"
        mpn = f"MPN{family:04d}{chr(65 + variant)}"
        near_collision = variant == 4 and family > 0
        if near_collision:
            mpn = f"MPN{family:04d}{chr(65 + 3)}X"  # near prior variant mpn
        products.append(
            {
                "id": f"prod_{i:05d}",
                "tenant_id": TENANT,
                "name": f"Industrial widget F{family:04d} {voltage}",
                "sku": sku,
                "mpn": mpn,
                "uom": "EA",
                "specs": {"voltage": voltage, "family": str(family), "model": f"M{variant}"},
                "supplier_ids": [sid],
                "supplier_skus": {sid: f"SP-{family:04d}-{variant}"},
                "aliases": [f"Widget {family}-{variant}"] if variant == 0 else [],
            }
        )

    cases: list[dict] = []

    def add_case(kind: str, query: dict, truth: str | None, expect_status: str, expect_auto: bool, category: str) -> None:
        key = f"{kind}:{category}:{len(cases)}:{query.get('raw_text','')}"
        cases.append(
            {
                "id": hashlib.sha256(key.encode()).hexdigest()[:16],
                "split": _split(key),
                "kind": kind,
                "category": category,
                "query": query,
                "truth_catalog_id": truth,
                "expect_status": expect_status,
                "expect_auto_matched": expect_auto,
            }
        )

    # Exact & supplier-sku coverage
    for i in range(0, NUM_PRODUCTS, 3):
        p = products[i]
        sid = p["supplier_ids"][0]
        add_case(
            "product",
            {
                "tenant_id": TENANT,
                "raw_text": p["name"],
                "sku": p["sku"],
                "supplier_id": sid,
            },
            p["id"],
            "confident",
            True,
            "exact_sku",
        )
    for i in range(0, NUM_PRODUCTS, 11):
        p = products[i]
        ss = p["supplier_skus"][p["supplier_ids"][0]]
        add_case(
            "product",
            {
                "tenant_id": TENANT,
                "raw_text": p["name"],
                "sku": ss,
                "supplier_id": p["supplier_ids"][0],
            },
            p["id"],
            "confident",
            True,
            "supplier_sku",
        )

    # OCR noise
    for i in range(0, min(80, NUM_PRODUCTS), 1):
        p = products[i * 12 % NUM_PRODUCTS]
        add_case(
            "product",
            {
                "tenant_id": TENANT,
                "raw_text": p["name"],
                "sku": _ocr(p["sku"]),
            },
            p["id"],
            "confident",
            True,
            "ocr_corrupt",
        )

    # Ambiguous: same family, wrong voltage in query specs
    for family in range(0, 200, 7):
        variants = [p for p in products if p["sku"].startswith(f"SKU-{family:04d}-")]
        if len(variants) < 2:
            continue
        target = variants[0]
        wrong_v = "48V" if target["specs"]["voltage"] != "48V" else "24V"
        add_case(
            "product",
            {
                "tenant_id": TENANT,
                "raw_text": target["name"],
                "sku": target["sku"],
                "specs": {"voltage": wrong_v, "family": str(family)},
            },
            None,
            "ambiguous",
            False,
            "spec_conflict",
        )

    # Out of catalog
    for j in range(40):
        add_case(
            "product",
            {
                "tenant_id": TENANT,
                "raw_text": f"Non-catalog item ZZ-{j:04d}",
                "sku": f"ZZ-{j:04d}",
                "out_of_catalog_hint": True,
            },
            None,
            "out_of_catalog",
            False,
            "out_of_catalog",
        )

    # Unit mismatch
    for i in range(0, 60):
        p = products[i * 17 % NUM_PRODUCTS]
        add_case(
            "product",
            {
                "tenant_id": TENANT,
                "raw_text": p["name"],
                "sku": p["sku"],
                "mpn": p["mpn"],
                "uom": "BOX",
                "specs": dict(p["specs"]),
            },
            p["id"],
            "ambiguous",
            False,
            "unit_mismatch",
        )

    # Suppliers
    for s in suppliers:
        add_case(
            "supplier",
            {"tenant_id": TENANT, "raw_text": s["name"]},
            s["id"],
            "confident",
            True,
            "supplier_exact",
        )
    for s in suppliers:
        for al in s["aliases"]:
            add_case(
                "supplier",
                {"tenant_id": TENANT, "raw_text": al},
                s["id"],
                "confident",
                True,
                "supplier_alias",
            )

    assert len(products) >= 1000
    assert len(cases) >= 300

    manifest = {
        "schema_version": 2,
        "seed": SEED,
        "catalog": {"suppliers": suppliers, "products": products},
        "cases": cases,
        "split_counts": {s: sum(1 for c in cases if c["split"] == s) for s in ("development", "calibration", "held_out")},
        "integrity": {
            "held_out_sealed_policy": "Routine benchmarks evaluate development+calibration only; held_out requires PRISM_EVAL_HELD_OUT=1",
            "metric_denominators_doc": "experiments/output/phase3a_metric_definitions.json",
        },
    }
    OUT.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps({"products": len(products), "cases": len(cases), "splits": manifest["split_counts"]}, indent=2))


if __name__ == "__main__":
    main()