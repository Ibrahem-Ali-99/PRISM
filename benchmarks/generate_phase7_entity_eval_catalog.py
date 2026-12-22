"""Phase 7 entity evaluation catalog + document partitions (no ground-truth matching oracles)."""

from __future__ import annotations

import hashlib
import json
import random
from pathlib import Path

from prism_intelligence.matching.normalize import normalize_sku, normalize_text

ROOT = Path(__file__).resolve().parents[1]
BASE_MATCH = json.loads((ROOT / "benchmarks" / "matching" / "manifest.json").read_text(encoding="utf-8"))
SUITE_MANIFEST = ROOT / "benchmarks" / "suite" / "manifest.json"
SEALED_MANIFEST = ROOT / "benchmarks" / "phase7_sealed" / "manifest.json"
OUT_DIR = ROOT / "benchmarks" / "phase7_entity_eval"
MATCH_OUT = OUT_DIR / "matching_manifest.json"
DOC_OUT = OUT_DIR / "document_manifest.json"

RNG = random.Random(88102)
TENANT = "tenant_benchmark"


def main() -> None:
    catalog = json.loads(json.dumps(BASE_MATCH["catalog"]))
    suppliers = {s["name"]: s for s in catalog["suppliers"]}
    products = list(catalog["products"])

    def add_supplier(name: str, aliases: list[str], *, conflict_alias: str | None = None) -> str:
        sid = f"sup_p7_{hashlib.sha256(name.encode()).hexdigest()[:8]}"
        alias_list = list(dict.fromkeys(aliases + ([conflict_alias] if conflict_alias else [])))
        suppliers[name] = {
            "id": sid,
            "tenant_id": TENANT,
            "name": name,
            "aliases": [a for a in alias_list if a],
        }
        return sid

    # D7 sealed suppliers — must exist in catalog for eligible-invoice automation metrics.
    if SEALED_MANIFEST.is_file():
        sealed = json.loads(SEALED_MANIFEST.read_text(encoding="utf-8"))
        for doc in sealed["documents"]:
            vendor = doc["ground_truth"]["vendor"]
            if vendor not in suppliers:
                short = vendor.split()[1] if len(vendor.split()) > 1 else vendor
                add_supplier(vendor, [short, f"{short} Ltd"])
            sid = suppliers[vendor]["id"]
            for li in doc["ground_truth"].get("line_items") or []:
                sku = li["sku"]
                pid = f"prd_p7_{hashlib.sha256(sku.encode()).hexdigest()[:10]}"
                if not any(p.get("sku") == sku for p in products):
                    products.append(
                        {
                            "id": pid,
                            "tenant_id": TENANT,
                            "name": li.get("description", sku)[:80],
                            "sku": sku,
                            "supplier_ids": [sid],
                            "supplier_skus": {sid: sku},
                            "aliases": [],
                        }
                    )

    # Deliberate ambiguity / out-of-catalog fixtures.
    add_supplier("P7 Ambiguous Wholesale", ["Shared Wholesale Name"], conflict_alias="Shared Wholesale Name")
    add_supplier("P7 Unseen Alias Trading", ["Never-Before-Seen Vendor Label"])
    products.append(
        {
            "id": "prd_p7_ooc_0001",
            "tenant_id": TENANT,
            "name": "Out of catalog experimental part",
            "sku": "OOC-P7-0001",
            "supplier_ids": [],
            "supplier_skus": {},
            "aliases": ["Phantom SKU"],
        }
    )

    suite = json.loads(SUITE_MANIFEST.read_text(encoding="utf-8"))
    documents: list[dict] = []
    for entry in suite["documents"]:
        if entry["ground_truth"].get("document_type") != "invoice":
            continue
        if entry["split"] not in {"development", "calibration", "held_out"}:
            continue
        documents.append(
            {
                "id": entry["id"],
                "path": f"../suite/{entry['path']}",
                "format": entry["format"],
                "split": entry["split"],
                "source": "suite",
            }
        )

    if SEALED_MANIFEST.is_file():
        sealed = json.loads(SEALED_MANIFEST.read_text(encoding="utf-8"))
        for entry in sealed["documents"]:
            if entry["ground_truth"].get("document_type") != "invoice":
                continue
            documents.append(
                {
                    "id": entry["id"],
                    "path": f"../phase7_sealed/{entry['path']}",
                    "format": entry["format"],
                    "split": "sealed",
                    "source": "phase7_sealed",
                }
            )

    by_split = {"development": [], "calibration": [], "held_out": [], "sealed": []}
    for doc in documents:
        by_split.setdefault(doc["split"], []).append(doc)

    match_payload = {
        "schema_version": 3,
        "phase": "7_entity_eval",
        "seed": 88102,
        "catalog": {"suppliers": list(suppliers.values()), "products": products},
    }
    doc_payload = {
        "schema_version": 1,
        "phase": "7_entity_eval",
        "note": "Diagnostic-only: prior phase7_sealed without catalog; use this for automation coverage.",
        "splits": {k: len(v) for k, v in by_split.items()},
        "total_documents": len(documents),
        "documents": documents,
    }
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    MATCH_OUT.write_text(json.dumps(match_payload, indent=2), encoding="utf-8")
    DOC_OUT.write_text(json.dumps(doc_payload, indent=2), encoding="utf-8")
    print(
        json.dumps(
            {
                "suppliers": len(match_payload["catalog"]["suppliers"]),
                "products": len(products),
                "documents": len(documents),
                "splits": doc_payload["splits"],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()