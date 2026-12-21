"""Exact identifier matching."""

from __future__ import annotations

from prism_intelligence.matching.normalize import normalize_identifier, normalize_sku, normalize_text
from prism_intelligence.matching.types import (
    CatalogProduct,
    CatalogSupplier,
    EntityQuery,
    MatchCandidate,
    MatchEvidence,
    MatchMethod,
)


def match_supplier_exact(
    query: EntityQuery, suppliers: list[CatalogSupplier]
) -> list[MatchCandidate]:
    raw = normalize_text(query.raw_text)
    nid = normalize_identifier(query.raw_text)
    hits: list[MatchCandidate] = []
    for sup in suppliers:
        if sup.tenant_id != query.tenant_id:
            continue
        evidence: list[MatchEvidence] = []
        score = 0.0
        if sup.normalized_name == raw and raw:
            evidence.append(MatchEvidence(method=MatchMethod.EXACT_ID, detail="name_exact", score=1.0))
            score = 1.0
        if nid and normalize_identifier(sup.name) == nid:
            evidence.append(MatchEvidence(method=MatchMethod.NORMALIZED_ID, detail="name_normalized", score=0.99))
            score = max(score, 0.99)
        for alias in sup.aliases:
            if normalize_text(alias) == raw or normalize_identifier(alias) == nid:
                evidence.append(
                    MatchEvidence(method=MatchMethod.SUPPLIER_ALIAS, detail=f"alias:{alias}", score=0.98)
                )
                score = max(score, 0.98)
        if evidence:
            hits.append(
                MatchCandidate(catalog_id=sup.id, display_name=sup.name, score=score, evidence=evidence)
            )
    return sorted(hits, key=lambda c: c.score, reverse=True)


def match_product_exact(
    query: EntityQuery, products: list[CatalogProduct]
) -> list[MatchCandidate]:
    sku_q = normalize_sku(query.sku or query.raw_text)
    mpn_q = normalize_identifier(query.mpn or query.sku or "")
    nid = normalize_identifier(query.raw_text)
    hits: list[MatchCandidate] = []
    for prod in products:
        if prod.tenant_id != query.tenant_id:
            continue
        evidence: list[MatchEvidence] = []
        score = 0.0
        if sku_q and prod.normalized_sku and prod.normalized_sku == sku_q:
            evidence.append(MatchEvidence(method=MatchMethod.EXACT_ID, detail="sku_exact", score=1.0))
            score = 1.0
        if mpn_q and prod.normalized_mpn and prod.normalized_mpn == mpn_q:
            evidence.append(MatchEvidence(method=MatchMethod.EXACT_ID, detail="mpn_exact", score=0.99))
            score = max(score, 0.99)
        if query.supplier_id and query.supplier_id in prod.supplier_skus:
            ss = normalize_sku(prod.supplier_skus[query.supplier_id])
            if sku_q and ss == sku_q:
                evidence.append(
                    MatchEvidence(method=MatchMethod.SUPPLIER_ALIAS, detail="supplier_sku_exact", score=1.0)
                )
                score = max(score, 1.0)
        if nid and prod.normalized_sku and normalize_identifier(prod.normalized_sku) == nid:
            evidence.append(MatchEvidence(method=MatchMethod.NORMALIZED_ID, detail="sku_normalized", score=0.97))
            score = max(score, 0.97)
        for alias in prod.aliases:
            if normalize_sku(alias) == sku_q or normalize_identifier(alias) == nid:
                evidence.append(MatchEvidence(method=MatchMethod.SUPPLIER_ALIAS, detail=f"alias:{alias}", score=0.96))
                score = max(score, 0.96)
        if evidence:
            hits.append(
                MatchCandidate(catalog_id=prod.id, display_name=prod.name, score=score, evidence=evidence)
            )
    return sorted(hits, key=lambda c: c.score, reverse=True)