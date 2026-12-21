"""Business compatibility rules — hard blocks and spec checks."""

from __future__ import annotations

from prism_intelligence.matching.normalize import normalize_identifier, normalize_sku
from prism_intelligence.matching.types import CatalogProduct, EntityQuery, MatchCandidate, MatchMethod


def specs_compatible(query: EntityQuery, product: CatalogProduct) -> tuple[bool, str | None]:
    """Return (compatible, violation_code)."""
    q_specs = query.specs or {}
    p_specs = product.specs or {}
    if not q_specs and not p_specs:
        return True, None
    for key in ("voltage", "model", "series", "pitch_mm"):
        if key in q_specs and key in p_specs:
            if normalize_identifier(str(q_specs[key])) != normalize_identifier(str(p_specs[key])):
                return False, f"spec_conflict:{key}"
    if query.uom and product.uom:
        qu = normalize_identifier(query.uom)
        pu = normalize_identifier(product.uom)
        if qu and pu and qu not in {pu, "ea", "each"} and pu not in {qu, "ea", "each"}:
            return False, "unit_incompatible"
    return True, None


def mpn_near_collision(query: EntityQuery, product: CatalogProduct) -> bool:
    q = normalize_identifier(query.mpn or query.sku)
    p = normalize_identifier(product.mpn or product.sku)
    if not q or not p or q == p:
        return False
    if len(q) >= 6 and len(p) >= 6 and q[:-1] == p[:-1]:
        return True
    return False


def filter_by_rules(
    query: EntityQuery,
    candidates: list[MatchCandidate],
    products_by_id: dict[str, CatalogProduct],
) -> tuple[list[MatchCandidate], list[str]]:
    violations: list[str] = []
    kept: list[MatchCandidate] = []
    for cand in candidates:
        prod = products_by_id.get(cand.catalog_id)
        if not prod:
            kept.append(cand)
            continue
        ok, code = specs_compatible(query, prod)
        if not ok and code:
            violations.append(f"{prod.id}:{code}")
            continue
        if mpn_near_collision(query, prod) and not any(
            e.method == MatchMethod.EXACT_ID for e in cand.evidence
        ):
            violations.append(f"{prod.id}:mpn_near_collision")
            continue
        kept.append(cand)
    return kept, violations


def duplicate_top_ids(candidates: list[MatchCandidate], *, tie_delta: float = 0.03) -> bool:
    if len(candidates) < 2:
        return False
    top = candidates[0].score
    tied = [c for c in candidates if top - c.score <= tie_delta]
    return len({c.catalog_id for c in tied}) > 1