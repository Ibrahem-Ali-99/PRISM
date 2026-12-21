"""Semantic embedding similarity via Ollama (nomic-embed-text)."""

from __future__ import annotations

import hashlib
import math
import os
from typing import Callable

import httpx

from prism_intelligence.matching.normalize import tokens_for_fuzzy
from prism_intelligence.matching.types import (
    CatalogProduct,
    CatalogSupplier,
    EntityQuery,
    MatchCandidate,
    MatchEvidence,
    MatchMethod,
)

_EMBED_CACHE: dict[str, list[float]] = {}


def _cache_key(model: str, text: str) -> str:
    return hashlib.sha256(f"{model}:{text}".encode()).hexdigest()


def embed_text(text: str, *, model: str | None = None, base_url: str | None = None) -> list[float] | None:
    if not text.strip():
        return None
    model = model or os.environ.get("PRISM_EMBED_MODEL", "nomic-embed-text")
    base_url = (base_url or os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434")).rstrip("/")
    key = _cache_key(model, text)
    if key in _EMBED_CACHE:
        return _EMBED_CACHE[key]
    try:
        resp = httpx.post(
            f"{base_url}/api/embeddings",
            json={"model": model, "prompt": text},
            timeout=30.0,
        )
        resp.raise_for_status()
        vec = resp.json().get("embedding")
        if isinstance(vec, list):
            _EMBED_CACHE[key] = [float(x) for x in vec]
            return _EMBED_CACHE[key]
    except Exception:  # noqa: BLE001
        return None
    return None


def cosine(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)


def match_supplier_semantic(
    query: EntityQuery,
    suppliers: list[CatalogSupplier],
    *,
    embed_fn: Callable[[str], list[float] | None] | None = None,
    min_score: float = 0.72,
) -> list[MatchCandidate]:
    embed = embed_fn or (lambda t: embed_text(t))
    q_vec = embed(tokens_for_fuzzy(query.raw_text))
    if not q_vec:
        return []
    hits: list[MatchCandidate] = []
    for sup in suppliers:
        if sup.tenant_id != query.tenant_id:
            continue
        text = " ".join([sup.name, *sup.aliases])
        vec = embed(tokens_for_fuzzy(text))
        if not vec:
            continue
        score = cosine(q_vec, vec)
        if score >= min_score:
            hits.append(
                MatchCandidate(
                    catalog_id=sup.id,
                    display_name=sup.name,
                    score=score,
                    evidence=[
                        MatchEvidence(method=MatchMethod.SEMANTIC, detail="embedding_cosine", score=score)
                    ],
                )
            )
    return sorted(hits, key=lambda c: c.score, reverse=True)[:10]


def match_product_semantic(
    query: EntityQuery,
    products: list[CatalogProduct],
    *,
    embed_fn: Callable[[str], list[float] | None] | None = None,
    min_score: float = 0.7,
) -> list[MatchCandidate]:
    embed = embed_fn or (lambda t: embed_text(t))
    needle = " ".join(
        filter(None, [query.raw_text, query.sku, query.mpn, query.specs.get("description") if query.specs else None])
    )
    q_vec = embed(tokens_for_fuzzy(needle))
    if not q_vec:
        return []
    hits: list[MatchCandidate] = []
    for prod in products:
        if prod.tenant_id != query.tenant_id:
            continue
        vec = prod.embedding or embed(
            tokens_for_fuzzy(" ".join(filter(None, [prod.name, prod.sku, prod.mpn, *prod.aliases])))
        )
        if not vec:
            continue
        score = cosine(q_vec, vec)
        if score >= min_score:
            hits.append(
                MatchCandidate(
                    catalog_id=prod.id,
                    display_name=prod.name,
                    score=score,
                    evidence=[
                        MatchEvidence(method=MatchMethod.SEMANTIC, detail="embedding_cosine", score=score)
                    ],
                )
            )
    return sorted(hits, key=lambda c: c.score, reverse=True)[:10]