"""Catalog indexes for candidate retrieval (avoids full-catalog fuzzy scans)."""

from __future__ import annotations

from prism_intelligence.matching.normalize import normalize_identifier, normalize_sku, tokens_for_fuzzy
from prism_intelligence.matching.types import CatalogProduct, CatalogSupplier


class CatalogIndex:
    def __init__(self, suppliers: list[CatalogSupplier], products: list[CatalogProduct]) -> None:
        self.suppliers = suppliers
        self.products = products
        self._sku: dict[str, list[str]] = {}
        self._mpn: dict[str, list[str]] = {}
        self._token: dict[str, list[str]] = {}
        for p in products:
            if p.normalized_sku:
                self._sku.setdefault(p.normalized_sku, []).append(p.id)
            if p.normalized_mpn:
                self._mpn.setdefault(p.normalized_mpn, []).append(p.id)
            for tok in tokens_for_fuzzy(p.name).split():
                if len(tok) >= 3:
                    self._token.setdefault(tok, []).append(p.id)

    def product_candidates(self, *, sku: str | None, mpn: str | None, text: str, limit: int = 80) -> list[CatalogProduct]:
        ids: set[str] = set()
        ns = normalize_sku(sku) if sku else ""
        nm = normalize_identifier(mpn) if mpn else ""
        if ns and ns in self._sku:
            ids.update(self._sku[ns])
        if nm and nm in self._mpn:
            ids.update(self._mpn[nm])
        for tok in tokens_for_fuzzy(text).split():
            if len(tok) >= 3 and tok in self._token:
                ids.update(self._token[tok][:40])
        if not ids:
            return self.products[: min(limit, len(self.products))]
        by_id = {p.id: p for p in self.products}
        return [by_id[i] for i in list(ids)[:limit] if i in by_id]