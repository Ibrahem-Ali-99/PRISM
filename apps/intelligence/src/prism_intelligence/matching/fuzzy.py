"""Fuzzy string matching for suppliers and products."""

from __future__ import annotations

from rapidfuzz import fuzz

from prism_intelligence.matching.normalize import tokens_for_fuzzy
from prism_intelligence.matching.types import (
    CatalogProduct,
    CatalogSupplier,
    EntityQuery,
    MatchCandidate,
    MatchEvidence,
    MatchMethod,
)


def _fuzzy_score(a: str, b: str) -> float:
    if not a or not b:
        return 0.0
    return max(
        fuzz.token_sort_ratio(a, b),
        fuzz.partial_ratio(a, b),
        fuzz.WRatio(a, b),
    ) / 100.0


def match_supplier_fuzzy(
    query: EntityQuery, suppliers: list[CatalogSupplier], *, min_score: float = 0.82
) -> list[MatchCandidate]:
    needle = tokens_for_fuzzy(query.raw_text)
    hits: list[MatchCandidate] = []
    for sup in suppliers:
        if sup.tenant_id != query.tenant_id:
            continue
        best = _fuzzy_score(needle, tokens_for_fuzzy(sup.name))
        detail = sup.name
        for alias in sup.aliases:
            alias_score = _fuzzy_score(needle, tokens_for_fuzzy(alias))
            if alias_score > best:
                best = alias_score
                detail = alias
        if best >= min_score:
            hits.append(
                MatchCandidate(
                    catalog_id=sup.id,
                    display_name=sup.name,
                    score=best,
                    evidence=[
                        MatchEvidence(method=MatchMethod.FUZZY, detail=f"fuzzy:{detail}", score=best)
                    ],
                )
            )
    return sorted(hits, key=lambda c: c.score, reverse=True)[:10]


def match_product_fuzzy(
    query: EntityQuery, products: list[CatalogProduct], *, min_score: float = 0.8
) -> list[MatchCandidate]:
    needle = tokens_for_fuzzy(query.raw_text or query.sku or "")
    if query.sku:
        needle = f"{needle} {tokens_for_fuzzy(query.sku)}".strip()
    hits: list[MatchCandidate] = []
    for prod in products:
        if prod.tenant_id != query.tenant_id:
            continue
        corpus = " ".join(
            filter(None, [prod.name, prod.sku or "", prod.mpn or "", " ".join(prod.aliases)])
        )
        best = _fuzzy_score(needle, tokens_for_fuzzy(corpus))
        if best >= min_score:
            hits.append(
                MatchCandidate(
                    catalog_id=prod.id,
                    display_name=prod.name,
                    score=best,
                    evidence=[
                        MatchEvidence(method=MatchMethod.FUZZY, detail="fuzzy_name_sku_bundle", score=best)
                    ],
                )
            )
    return sorted(hits, key=lambda c: c.score, reverse=True)[:10]