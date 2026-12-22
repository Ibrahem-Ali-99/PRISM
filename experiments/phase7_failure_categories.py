"""Map readiness reason strings to Phase 7 failure taxonomy."""

from __future__ import annotations

import re
from typing import Literal

Category = Literal[
    "extraction_quality",
    "ocr_errors",
    "confidence_or_source",
    "entity_matching",
    "financial_validation",
    "reconciliation",
    "unnecessary_abstention",
    "other",
]

_PREFIX_RULES: list[tuple[re.Pattern[str], Category]] = [
    (re.compile(r"^scan_default_review_required$"), "unnecessary_abstention"),
    (re.compile(r"^low_confidence_fields:"), "confidence_or_source"),
    (re.compile(r"^missing_source_attribution:"), "confidence_or_source"),
    (re.compile(r"^weak_evidence_basis:"), "confidence_or_source"),
    (re.compile(r"^llm_unverified_field:"), "confidence_or_source"),
    (re.compile(r"^validation_failed_basis:"), "confidence_or_source"),
    (re.compile(r"^missing_field:"), "extraction_quality"),
    (re.compile(r"^degenerate_field:"), "extraction_quality"),
    (re.compile(r"^field_validation:"), "extraction_quality"),
    (re.compile(r"^validation:"), "financial_validation"),
    (re.compile(r"^entity_"), "entity_matching"),
    (re.compile(r"^reconciliation"), "reconciliation"),
    (re.compile(r"^supplier_"), "entity_matching"),
    (re.compile(r"^line_item_"), "entity_matching"),
    (re.compile(r"^entity_matching"), "entity_matching"),
    (re.compile(r"^processing_error"), "ocr_errors"),
]


def categorize_reason(reason: str) -> Category:
    for pattern, category in _PREFIX_RULES:
        if pattern.search(reason):
            return category
    if "ocr" in reason.lower():
        return "ocr_errors"
    return "other"


def primary_category(reasons: list[str]) -> Category:
    if not reasons:
        return "other"
    ranked = [categorize_reason(r) for r in reasons]
    if "scan_default_review_required" in reasons:
        return "unnecessary_abstention"
    order: list[Category] = [
        "financial_validation",
        "extraction_quality",
        "entity_matching",
        "ocr_errors",
        "confidence_or_source",
        "unnecessary_abstention",
        "reconciliation",
        "other",
    ]
    for cat in order:
        if cat in ranked:
            return cat
    return ranked[0]