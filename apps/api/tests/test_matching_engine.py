"""Hybrid entity matcher regression tests."""

from __future__ import annotations

import json
from pathlib import Path

from prism_intelligence.matching import HybridMatcher
from prism_intelligence.matching.normalize import normalize_identifier, normalize_sku, normalize_text
from prism_intelligence.matching.types import CatalogProduct, CatalogSupplier, EntityQuery, MatchStatus

MANIFEST = Path(__file__).resolve().parents[3] / "benchmarks" / "matching" / "manifest.json"


def _load_catalog() -> tuple[list[CatalogSupplier], list[CatalogProduct]]:
    if not MANIFEST.exists():
        import subprocess
        import sys

        subprocess.run(
            [sys.executable, str(MANIFEST.parent / "generate_matching_suite.py")],
            check=True,
        )
    data = json.loads(MANIFEST.read_text(encoding="utf-8"))
    suppliers = [
        CatalogSupplier(
            id=s["id"],
            tenant_id=s["tenant_id"],
            name=s["name"],
            normalized_name=normalize_text(s["name"]),
            aliases=s.get("aliases", []),
        )
        for s in data["catalog"]["suppliers"]
    ]
    products = [
        CatalogProduct(
            id=p["id"],
            tenant_id=p["tenant_id"],
            name=p["name"],
            sku=p.get("sku"),
            normalized_sku=normalize_sku(p.get("sku")),
            mpn=p.get("mpn"),
            normalized_mpn=normalize_identifier(p.get("mpn")),
            uom=p.get("uom"),
            specs=p.get("specs", {}),
            supplier_ids=p.get("supplier_ids", []),
            supplier_skus=p.get("supplier_skus", {}),
            aliases=p.get("aliases", []),
        )
        for p in data["catalog"]["products"]
    ]
    return suppliers, products


def test_hybrid_exact_supplier_match() -> None:
    suppliers, products = _load_catalog()
    matcher = HybridMatcher(suppliers, products)
    target = suppliers[0]
    result = matcher.match_supplier(EntityQuery(tenant_id="tenant_benchmark", raw_text=target.name))
    assert result.status == MatchStatus.CONFIDENT
    assert result.auto_matched
    assert result.selected_id == target.id


def test_semantic_only_never_auto_product() -> None:
    suppliers, products = _load_catalog()
    matcher = HybridMatcher(suppliers, products)
    result = matcher.match_product(
        EntityQuery(
            tenant_id="tenant_benchmark",
            raw_text="industrial voltage widget component",
            sku="",
        )
    )
    if result.status == MatchStatus.CONFIDENT:
        assert result.auto_matched is False
    else:
        assert result.status in {MatchStatus.AMBIGUOUS, MatchStatus.UNMATCHED}


def test_out_of_catalog_flag() -> None:
    suppliers, products = _load_catalog()
    matcher = HybridMatcher(suppliers, products)
    result = matcher.match_product(
        EntityQuery(
            tenant_id="tenant_benchmark",
            raw_text="ZZ-404",
            sku="ZZ-404",
            out_of_catalog_hint=True,
        )
    )
    assert result.status == MatchStatus.OUT_OF_CATALOG
    assert not result.auto_matched