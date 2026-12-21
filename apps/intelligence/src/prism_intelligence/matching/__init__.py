"""Entity resolution — supplier and product matching."""

from prism_intelligence.matching.hybrid import HybridMatcher
from prism_intelligence.matching.types import (
    CatalogProduct,
    CatalogSupplier,
    EntityQuery,
    MatchCandidate,
    MatchResult,
    MatchStatus,
)

__all__ = [
    "CatalogProduct",
    "CatalogSupplier",
    "EntityQuery",
    "HybridMatcher",
    "MatchCandidate",
    "MatchResult",
    "MatchStatus",
]