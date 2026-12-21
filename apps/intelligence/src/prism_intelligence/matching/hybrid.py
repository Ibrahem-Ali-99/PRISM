"""Hybrid matcher combining exact, fuzzy, semantic, and business rules."""

from __future__ import annotations

from typing import Callable

from prism_intelligence.matching import exact, fuzzy, semantic
from prism_intelligence.matching.index import CatalogIndex
from prism_intelligence.matching.rules import duplicate_top_ids, filter_by_rules
from prism_intelligence.matching.types import (
    CatalogProduct,
    CatalogSupplier,
    EntityQuery,
    MatchCandidate,
    MatchEvidence,
    MatchMethod,
    MatchResult,
    MatchStatus,
)


def _merge_candidates(buckets: list[list[MatchCandidate]]) -> list[MatchCandidate]:
    merged: dict[str, MatchCandidate] = {}
    for bucket in buckets:
        for cand in bucket:
            existing = merged.get(cand.catalog_id)
            if not existing or cand.score > existing.score:
                merged[cand.catalog_id] = cand
            else:
                existing.evidence.extend(cand.evidence)
    return sorted(merged.values(), key=lambda c: c.score, reverse=True)


def _has_hard_id_match(cand: MatchCandidate) -> bool:
    return any(
        e.method in {MatchMethod.EXACT_ID, MatchMethod.NORMALIZED_ID, MatchMethod.SUPPLIER_ALIAS}
        and e.score >= 0.96
        for e in cand.evidence
    )


class HybridMatcher:
    def __init__(
        self,
        suppliers: list[CatalogSupplier],
        products: list[CatalogProduct],
        *,
        embed_fn: Callable[[str], list[float] | None] | None = None,
        auto_threshold: float = 0.97,
        enable_semantic: bool = False,
    ) -> None:
        self.suppliers = suppliers
        self.products = products
        self.products_by_id = {p.id: p for p in products}
        self.embed_fn = embed_fn
        self.enable_semantic = enable_semantic
        self._index = CatalogIndex(suppliers, products)

    @staticmethod
    def _skip_semantic(exact_hits: list[MatchCandidate], fuzzy_hits: list[MatchCandidate]) -> bool:
        if len(exact_hits) == 1 and _has_hard_id_match(exact_hits[0]):
            return True
        merged = _merge_candidates([exact_hits, fuzzy_hits])
        if not merged:
            return False
        top = merged[0]
        if _has_hard_id_match(top) and top.score >= 0.97:
            return True
        if len(merged) > 1 and top.score - merged[1].score >= 0.08:
            return any(e.method == MatchMethod.FUZZY for e in top.evidence) or _has_hard_id_match(top)
        return False

    def match_supplier(self, query: EntityQuery) -> MatchResult:
        if query.out_of_catalog_hint:
            return MatchResult(
                status=MatchStatus.OUT_OF_CATALOG,
                explanation="Query flagged out-of-catalog",
            )
        exact_hits = exact.match_supplier_exact(query, self.suppliers)
        if len(exact_hits) == 1 and exact_hits[0].score >= 0.98:
            top = exact_hits[0]
            return MatchResult(
                status=MatchStatus.CONFIDENT,
                selected_id=top.catalog_id,
                selected_display=top.display_name,
                confidence=top.score,
                auto_matched=True,
                candidates=exact_hits[:5],
                explanation="Exact/normalized supplier identifier match",
            )
        if len(exact_hits) > 1 and exact_hits[0].score == exact_hits[1].score:
            return MatchResult(
                status=MatchStatus.CONFLICT,
                candidates=exact_hits[:5],
                explanation="Multiple exact supplier identifier hits",
                blocking_rules=["duplicate_exact_supplier"],
            )
        fuzzy_hits = fuzzy.match_supplier_fuzzy(query, self.suppliers)
        semantic_hits: list[MatchCandidate] = []
        if self.enable_semantic and not self._skip_semantic(exact_hits, fuzzy_hits):
            semantic_hits = semantic.match_supplier_semantic(query, self.suppliers, embed_fn=self.embed_fn)
        merged = _merge_candidates([exact_hits, fuzzy_hits, semantic_hits])
        if not merged:
            return MatchResult(status=MatchStatus.UNMATCHED, explanation="No supplier candidates")
        top = merged[0]
        if duplicate_top_ids(merged):
            return MatchResult(
                status=MatchStatus.AMBIGUOUS,
                candidates=merged[:5],
                confidence=top.score,
                explanation="Tied supplier candidates across methods",
            )
        if _has_hard_id_match(top) and top.score >= self.auto_threshold:
            return MatchResult(
                status=MatchStatus.CONFIDENT,
                selected_id=top.catalog_id,
                selected_display=top.display_name,
                confidence=top.score,
                auto_matched=True,
                candidates=merged[:5],
                explanation="High-confidence identifier-backed supplier match",
            )
        if top.score >= 0.92 and any(e.method == MatchMethod.FUZZY for e in top.evidence):
            return MatchResult(
                status=MatchStatus.AMBIGUOUS,
                candidates=merged[:5],
                confidence=top.score,
                explanation="Fuzzy supplier match requires review",
            )
        if top.score >= 0.75 and all(e.method == MatchMethod.SEMANTIC for e in top.evidence):
            return MatchResult(
                status=MatchStatus.AMBIGUOUS,
                candidates=merged[:5],
                confidence=top.score,
                explanation="Semantic-only supplier similarity — review required",
                blocking_rules=["semantic_only_no_auto"],
            )
        return MatchResult(
            status=MatchStatus.UNMATCHED,
            candidates=merged[:5],
            confidence=top.score,
            explanation="Insufficient supplier match confidence",
        )

    def match_product(self, query: EntityQuery) -> MatchResult:
        if query.out_of_catalog_hint:
            return MatchResult(
                status=MatchStatus.OUT_OF_CATALOG,
                explanation="Line flagged out-of-catalog",
            )
        exact_hits = exact.match_product_exact(query, self.products)
        if len(exact_hits) == 1 and _has_hard_id_match(exact_hits[0]):
            top = exact_hits[0]
            prod = self.products_by_id.get(top.catalog_id)
            ok, code = (True, None)
            if prod:
                from prism_intelligence.matching.rules import specs_compatible

                ok, code = specs_compatible(query, prod)
            if ok:
                return MatchResult(
                    status=MatchStatus.CONFIDENT,
                    selected_id=top.catalog_id,
                    selected_display=top.display_name,
                    confidence=top.score,
                    auto_matched=True,
                    candidates=exact_hits[:5],
                    explanation="Exact SKU/MPN/supplier SKU match",
                )
            return MatchResult(
                status=MatchStatus.CONFLICT,
                candidates=exact_hits[:5],
                confidence=top.score,
                explanation=f"Identifier match blocked: {code}",
                blocking_rules=[code or "spec_block"],
            )
        if len(exact_hits) > 1 and exact_hits[0].score - exact_hits[1].score < 0.02:
            return MatchResult(
                status=MatchStatus.CONFLICT,
                candidates=exact_hits[:5],
                explanation="Conflicting product identifiers",
                blocking_rules=["duplicate_exact_product"],
            )
        pool = self._index.product_candidates(sku=query.sku, mpn=query.mpn, text=query.raw_text)
        fuzzy_hits = fuzzy.match_product_fuzzy(query, pool)
        semantic_hits = []
        if self.enable_semantic and not self._skip_semantic(exact_hits, fuzzy_hits):
            semantic_hits = semantic.match_product_semantic(query, pool, embed_fn=self.embed_fn)
        merged = _merge_candidates([exact_hits, fuzzy_hits, semantic_hits])
        filtered, violations = filter_by_rules(query, merged, self.products_by_id)
        merged = filtered
        if not merged:
            status = MatchStatus.UNMATCHED
            explanation = "No catalog products passed compatibility rules"
            if any("mpn_near_collision" in v for v in violations):
                status = MatchStatus.AMBIGUOUS
                explanation = "Near-identifier collision — requires human review"
            elif any("unit_incompatible" in v for v in violations):
                status = MatchStatus.CONFLICT
                explanation = "Unit of measure incompatible with catalog product"
            elif any("spec_conflict" in v for v in violations):
                status = MatchStatus.CONFLICT
                explanation = "Specification conflict with catalog product"
            elif violations and (exact_hits or fuzzy_hits):
                status = MatchStatus.AMBIGUOUS
                explanation = "Candidates blocked by rules — review required"
            return MatchResult(
                status=status,
                candidates=(exact_hits or fuzzy_hits)[:5],
                explanation=explanation,
                blocking_rules=violations,
            )
        top = merged[0]
        if duplicate_top_ids(merged):
            return MatchResult(
                status=MatchStatus.AMBIGUOUS,
                candidates=merged[:5],
                confidence=top.score,
                explanation="Ambiguous product — near-tied candidates",
                blocking_rules=violations,
            )
        if _has_hard_id_match(top) and top.score >= self.auto_threshold:
            return MatchResult(
                status=MatchStatus.CONFIDENT,
                selected_id=top.catalog_id,
                selected_display=top.display_name,
                confidence=top.score,
                auto_matched=True,
                candidates=merged[:5],
                explanation="High-confidence product identifier match",
            )
        semantic_only = top.evidence and all(e.method == MatchMethod.SEMANTIC for e in top.evidence)
        if semantic_only:
            return MatchResult(
                status=MatchStatus.AMBIGUOUS,
                candidates=merged[:5],
                confidence=top.score,
                explanation="Semantic-only product similarity — never auto-selected",
                blocking_rules=["semantic_only_no_auto", *violations],
            )
        if top.score >= 0.9 and any(e.method == MatchMethod.FUZZY for e in top.evidence):
            return MatchResult(
                status=MatchStatus.AMBIGUOUS,
                candidates=merged[:5],
                confidence=top.score,
                explanation="Fuzzy product match requires human review",
            )
        return MatchResult(
            status=MatchStatus.UNMATCHED,
            candidates=merged[:5],
            confidence=top.score,
            explanation="No auto-matchable product candidate",
            blocking_rules=violations,
        )