"""Types for catalog entity matching."""

from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class MatchStatus(str, Enum):
    CONFIDENT = "confident"
    AMBIGUOUS = "ambiguous"
    UNMATCHED = "unmatched"
    CONFLICT = "conflict"
    OUT_OF_CATALOG = "out_of_catalog"


class MatchMethod(str, Enum):
    EXACT_ID = "exact_identifier"
    NORMALIZED_ID = "normalized_identifier"
    SUPPLIER_ALIAS = "supplier_alias"
    FUZZY = "fuzzy_string"
    SEMANTIC = "semantic_embedding"
    ATTRIBUTE = "attribute_rule"
    BUSINESS_RULE = "business_rule"


class CatalogSupplier(BaseModel):
    id: str
    tenant_id: str
    name: str
    normalized_name: str
    erp_external_id: str | None = None
    aliases: list[str] = Field(default_factory=list)


class CatalogProduct(BaseModel):
    id: str
    tenant_id: str
    name: str
    sku: str | None = None
    normalized_sku: str | None = None
    mpn: str | None = None
    normalized_mpn: str | None = None
    uom: str | None = None
    specs: dict[str, Any] = Field(default_factory=dict)
    supplier_ids: list[str] = Field(default_factory=list)
    supplier_skus: dict[str, str] = Field(default_factory=dict)
    aliases: list[str] = Field(default_factory=list)
    embedding: list[float] | None = None


class EntityQuery(BaseModel):
    tenant_id: str
    raw_text: str
    normalized_text: str | None = None
    sku: str | None = None
    mpn: str | None = None
    supplier_id: str | None = None
    supplier_name: str | None = None
    uom: str | None = None
    specs: dict[str, Any] = Field(default_factory=dict)
    out_of_catalog_hint: bool = False


class MatchEvidence(BaseModel):
    method: MatchMethod
    detail: str
    score: float = 0.0


class MatchCandidate(BaseModel):
    catalog_id: str
    display_name: str
    score: float
    evidence: list[MatchEvidence] = Field(default_factory=list)


class MatchResult(BaseModel):
    status: MatchStatus
    selected_id: str | None = None
    selected_display: str | None = None
    confidence: float = 0.0
    auto_matched: bool = False
    candidates: list[MatchCandidate] = Field(default_factory=list)
    explanation: str = ""
    blocking_rules: list[str] = Field(default_factory=list)