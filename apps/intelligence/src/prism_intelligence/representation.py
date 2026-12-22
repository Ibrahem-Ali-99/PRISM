"""Unified document representation for extraction outputs."""

from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class DocumentType(str, Enum):
    INVOICE = "invoice"
    PURCHASE_ORDER = "purchase_order"
    GOODS_RECEIPT = "goods_receipt"
    UNKNOWN = "unknown"
    AMBIGUOUS = "ambiguous"


class ConfidenceBasis(str, Enum):
    DETERMINISTIC_TEXT = "deterministic_text_match"
    REGEX_PARSE = "regex_parse"
    TABLE_PARSE = "table_parse"
    OCR_LAYOUT = "ocr_layout"
    LLM_UNVERIFIED = "llm_unverified"
    MISSING = "missing"
    VALIDATION_FAILED = "validation_failed"


class BoundingBox(BaseModel):
    page: int
    x0: float
    y0: float
    x1: float
    y1: float


class SourceRef(BaseModel):
    page: int | None = None
    bbox: BoundingBox | None = None
    text_excerpt: str | None = None
    provider: str | None = None


class FieldValue(BaseModel):
    raw: str | None = None
    normalized: str | None = None
    confidence: float = 0.0
    confidence_basis: ConfidenceBasis = ConfidenceBasis.MISSING
    source: SourceRef | None = None
    validation_errors: list[str] = Field(default_factory=list)


class LineItem(BaseModel):
    sku: str | None = None
    description: str | None = None
    quantity: float | None = None
    unit_price: float | None = None
    tax: float | None = None
    line_total: float | None = None
    confidence: float = 0.0
    confidence_basis: ConfidenceBasis = ConfidenceBasis.MISSING
    source: SourceRef | None = None
    validation_errors: list[str] = Field(default_factory=list)


class ProcessingMetadata(BaseModel):
    providers_used: list[str] = Field(default_factory=list)
    primary_method: str = "none"
    latency_ms: float = 0.0
    init_ms: float | None = None
    cpu_seconds: float | None = None
    peak_rss_mb: float | None = None
    failures: list[str] = Field(default_factory=list)
    routing_log: list[str] = Field(default_factory=list)
    routed_to_ocr: bool = False
    routed_to_multimodal: bool = False
    scan_source: bool = False
    ollama_model: str | None = None
    financial_recovery_actions: list[str] = Field(default_factory=list)
    rollup_explanation: str | None = None


class UnifiedDocumentRepresentation(BaseModel):
    schema_version: int = 2
    document_type: DocumentType = DocumentType.UNKNOWN
    classification_confidence: float = 0.0
    fields: dict[str, FieldValue] = Field(default_factory=dict)
    line_items: list[LineItem] = Field(default_factory=list)
    currency: str | None = None
    validation_errors: list[str] = Field(default_factory=list)
    needs_review: bool = True
    processing: ProcessingMetadata = Field(default_factory=ProcessingMetadata)

    def to_review_payload(self, *, extraction_version: int, history: list[dict[str, Any]] | None = None) -> dict[str, Any]:
        """Serialize for API / UI consumption."""

        def field_out(name: str, fv: FieldValue) -> dict[str, Any]:
            return {
                "value": fv.normalized or fv.raw or "",
                "raw": fv.raw,
                "normalized": fv.normalized,
                "confidence": fv.confidence,
                "confidence_basis": fv.confidence_basis.value,
                "source": fv.source.model_dump() if fv.source else None,
                "validation_errors": fv.validation_errors,
                "sourceRef": f"{name}@p{fv.source.page}" if fv.source and fv.source.page else None,
            }

        line_out = []
        for row in self.line_items:
            line_out.append(
                {
                    "sku": row.sku or row.description or "",
                    "description": row.description,
                    "qty": row.quantity,
                    "unit_price": row.unit_price,
                    "tax": row.tax,
                    "line_total": row.line_total,
                    "confidence": row.confidence,
                    "confidence_basis": row.confidence_basis.value,
                    "source": row.source.model_dump() if row.source else None,
                    "validation_errors": row.validation_errors,
                }
            )

        blocking = [
            e
            for e in self.validation_errors
            if e.startswith("missing_required_field:")
            or e in (
                "financial_totals_inconsistent",
                "critical_field_llm_unverified",
                "line_items_vs_subtotal_mismatch",
                "line_items_vs_total_mismatch",
                "line_items_plus_tax_vs_total_mismatch",
            )
            or e.startswith("line_internal_inconsistent:")
        ]
        return {
            "schema_version": self.schema_version,
            "source": "extraction_pipeline",
            "document_type": self.document_type.value,
            "classification_confidence": self.classification_confidence,
            "extraction_method": self.processing.primary_method,
            "providers_used": self.processing.providers_used,
            "extraction_version": extraction_version,
            "needs_review": self.needs_review,
            "validation_errors": self.validation_errors,
            "blocking_validation_errors": blocking,
            "fields": {k: field_out(k, v) for k, v in self.fields.items()},
            "line_items": line_out,
            "currency": self.currency,
            "processing": self.processing.model_dump(),
            "history": history or [],
        }