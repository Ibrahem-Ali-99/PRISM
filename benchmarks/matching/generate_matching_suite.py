"""Synthetic catalog-matching benchmark (separate from document OCR suite)."""

from __future__ import annotations

import hashlib
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent / "manifest.json"
RNG = random.Random(42)

SUPPLIERS = [
    ("sup_acme", "Acme Supplies LLC", ["Acme Supply", "ACME SUPPLIES"]),
    ("sup_northwind", "Northwind Industrial", ["Northwind Indust.", "NWI"]),
    ("sup_contoso", "Contoso Parts Co", ["Contoso PartsCo", "Conioso Parts Co"]),
    ("sup_tailspin", "Tailspin Components", ["Tailspin Comp.", "Tobago Components"]),
]

PRODUCTS = [
    {
        "id": "prod_widget_a",
        "name": "Widget A 24V",
        "sku": "WIDGET-A",
        "mpn": "WDG-A-24V",
        "uom": "EA",
        "specs": {"voltage": "24V", "model": "A"},
        "supplier_skus": {"sup_acme": "ACM-WA-24"},
    },
    {
        "id": "prod_widget_a_dup",
        "name": "Widget A 48V",
        "sku": "WIDGET-A48",
        "mpn": "WDG-A-48V",
        "uom": "EA",
        "specs": {"voltage": "48V", "model": "A"},
        "supplier_skus": {"sup_acme": "ACM-WA-48"},
    },
    {
        "id": "prod_bolt_m8",
        "name": "Hex Bolt M8x40",
        "sku": "BOLT-M8-40",
        "mpn": "HX840-M8",
        "uom": "EA",
        "specs": {"pitch_mm": "1.25", "model": "M8"},
        "supplier_skus": {"sup_northwind": "NW-M8-40"},
    },
    {
        "id": "prod_bolt_m8_near",
        "name": "Hex Bolt M8x40 Stainless",
        "sku": "BOLT-M8-40-SS",
        "mpn": "HX840-M8S",
        "uom": "EA",
        "specs": {"pitch_mm": "1.25", "model": "M8-SS"},
        "supplier_skus": {"sup_northwind": "NW-M8-40S"},
    },
    {
        "id": "prod_orphan",
        "name": "Legacy Coupling XJ-9",
        "sku": "CPL-XJ9",
        "mpn": "XJ9-CPL",
        "uom": "EA",
        "specs": {"model": "XJ9"},
        "supplier_skus": {},
    },
]


def _split(i: int) -> str:
    r = i % 10
    if r == 9:
        return "held_out"
    if r >= 6:
        return "calibration"
    return "development"


def _case(
    *,
    idx: int,
    kind: str,
    query: dict,
    truth_id: str | None,
    expect_status: str,
    expect_auto: bool,
    category: str,
) -> dict:
    cid = hashlib.sha256(f"{idx}:{kind}:{query}".encode()).hexdigest()[:16]
    return {
        "id": cid,
        "split": _split(idx),
        "kind": kind,
        "category": category,
        "query": query,
        "truth_catalog_id": truth_id,
        "expect_status": expect_status,
        "expect_auto_matched": expect_auto,
    }


def main() -> None:
    catalog = {"suppliers": [], "products": []}
    for sid, name, aliases in SUPPLIERS:
        catalog["suppliers"].append(
            {"id": sid, "tenant_id": "tenant_benchmark", "name": name, "aliases": aliases}
        )
    for p in PRODUCTS:
        catalog["products"].append(
            {
                "id": p["id"],
                "tenant_id": "tenant_benchmark",
                "name": p["name"],
                "sku": p["sku"],
                "mpn": p["mpn"],
                "uom": p["uom"],
                "specs": p["specs"],
                "supplier_ids": list(p["supplier_skus"].keys()),
                "supplier_skus": p["supplier_skus"],
                "aliases": [],
            }
        )

    cases: list[dict] = []
    i = 0

    def add(**kwargs):
        nonlocal i
        cases.append(_case(idx=i, **kwargs))
        i += 1

    add(
        kind="supplier",
        query={"raw_text": "Acme Supplies LLC", "tenant_id": "tenant_benchmark"},
        truth_id="sup_acme",
        expect_status="confident",
        expect_auto=True,
        category="exact",
    )
    add(
        kind="supplier",
        query={"raw_text": "Conioso Parts Co", "tenant_id": "tenant_benchmark"},
        truth_id="sup_contoso",
        expect_status="confident",
        expect_auto=True,
        category="ocr_error",
    )
    add(
        kind="product",
        query={"raw_text": "Widget A", "sku": "WIDGET-A", "tenant_id": "tenant_benchmark", "supplier_id": "sup_acme"},
        truth_id="prod_widget_a",
        expect_status="confident",
        expect_auto=True,
        category="exact_sku",
    )
    add(
        kind="product",
        query={
            "raw_text": "Hex Bolt M8x40",
            "mpn": "HX840-M8",
            "tenant_id": "tenant_benchmark",
            "specs": {"voltage": "24V", "model": "A"},
        },
        truth_id=None,
        expect_status="confident",
        expect_auto=True,
        category="exact_mpn",
    )
    # fix last case - mpn exact for bolt
    cases[-1]["query"] = {
        "raw_text": "Hex Bolt M8x40",
        "mpn": "HX840-M8",
        "tenant_id": "tenant_benchmark",
        "specs": {"pitch_mm": "1.25"},
    }
    cases[-1]["truth_catalog_id"] = "prod_bolt_m8"

    add(
        kind="product",
        query={
            "raw_text": "Hex Bolt M8x40 SS",
            "mpn": "HX840-M8S",
            "tenant_id": "tenant_benchmark",
            "specs": {"pitch_mm": "1.25", "model": "M8-SS"},
        },
        truth_id="prod_bolt_m8_near",
        expect_status="confident",
        expect_auto=True,
        category="near_mpn_distinct_spec",
    )
    add(
        kind="product",
        query={
            "raw_text": "Widget A 48 volt",
            "sku": "WIDGET-A48",
            "tenant_id": "tenant_benchmark",
            "supplier_id": "sup_acme",
        },
        truth_id="prod_widget_a_dup",
        expect_status="confident",
        expect_auto=True,
        category="voltage_variant",
    )
    add(
        kind="product",
        query={
            "raw_text": "Widget A",
            "sku": "WIDGET-A",
            "tenant_id": "tenant_benchmark",
            "specs": {"voltage": "48V"},
        },
        truth_id=None,
        expect_status="ambiguous",
        expect_auto=False,
        category="ambiguous_description",
    )
    add(
        kind="product",
        query={
            "raw_text": "Non-catalog gasket ZZ-404",
            "sku": "ZZ-404",
            "tenant_id": "tenant_benchmark",
            "out_of_catalog_hint": True,
        },
        truth_id=None,
        expect_status="out_of_catalog",
        expect_auto=False,
        category="out_of_catalog",
    )
    add(
        kind="product",
        query={
            "raw_text": "Bolt M8",
            "mpn": "HX840-M8",
            "tenant_id": "tenant_benchmark",
            "uom": "BOX",
            "specs": {"pitch_mm": "1.25"},
        },
        truth_id="prod_bolt_m8",
        expect_status="ambiguous",
        expect_auto=False,
        category="unit_mismatch",
    )
    add(
        kind="supplier",
        query={"raw_text": "Northwind Indust.", "tenant_id": "tenant_benchmark"},
        truth_id="sup_northwind",
        expect_status="confident",
        expect_auto=True,
        category="abbreviation",
    )

    # Expand with perturbations to reach >= 80 cases
    templates = list(cases)
    for t in templates:
        if len(cases) >= 96:
            break
        q = dict(t["query"])
        if t["kind"] == "product" and q.get("sku"):
            q["sku"] = q["sku"].replace("-", " ")
            cases.append(
                _case(
                    idx=i,
                    kind=t["kind"],
                    query=q,
                    truth_id=t["truth_catalog_id"],
                    expect_status=t["expect_status"],
                    expect_auto=t["expect_auto_matched"],
                    category=f"{t['category']}_punct",
                )
            )
            i += 1

    for prod in PRODUCTS:
        for sup_id, sup_sku in prod["supplier_skus"].items():
            add(
                kind="product",
                query={
                    "raw_text": prod["name"],
                    "sku": sup_sku,
                    "tenant_id": "tenant_benchmark",
                    "supplier_id": sup_id,
                },
                truth_id=prod["id"],
                expect_status="confident",
                expect_auto=True,
                category="supplier_sku_exact",
            )
    for sid, name, aliases in SUPPLIERS:
        for alias in aliases:
            add(
                kind="supplier",
                query={"raw_text": alias, "tenant_id": "tenant_benchmark"},
                truth_id=sid,
                expect_status="confident",
                expect_auto=True,
                category="supplier_alias",
            )

    manifest = {
        "schema_version": 1,
        "catalog": catalog,
        "cases": cases,
        "split_counts": {
            s: sum(1 for c in cases if c["split"] == s) for s in ("development", "calibration", "held_out")
        },
    }
    OUT.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps(manifest["split_counts"], indent=2))


if __name__ == "__main__":
    main()