"""Evidence-based confidence gates — block silent auto-pass into reconciliation/approval."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from prism_intelligence.evaluation import CRITICAL_BY_TYPE
from prism_intelligence.field_confidence import enrich_review_payload_fields

DEFAULT_MIN_CRITICAL_CONFIDENCE = 0.75
DEFAULT_MIN_ENTITY_AUTO_CONFIDENCE = 0.92

_AUTO_READY_BASES = frozenset(
    {
        "deterministic_text_match",
        "regex_parse",
        "table_parse",
        "ocr_layout",
    }
)

_BLOCKING_VALIDATION_PREFIXES = (
    "missing_required_field:",
    "financial_totals_inconsistent",
    "critical_field_llm_unverified",
    "processing_error",
)

PRICE_DISCREPANCY_BLOCKER = "reconciliation_price_discrepancy"

_ROLLUP_MISMATCH_PREFIXES = (
    "line_items_vs_subtotal_mismatch",
    "line_items_vs_total_mismatch",
    "line_items_plus_tax_vs_total_mismatch",
)


@dataclass
class ReadinessAssessment:
    ready_for_approval_without_correction: bool
    requires_human_intervention: bool
    reasons: list[str]
    critical_field_confidence: dict[str, float]
    low_confidence_fields: list[str]
    entity_blockers: list[str]
    reconciliation_blockers: list[str]


def _field_confidence(fields: dict, key: str) -> float | None:
    raw = fields.get(key)
    if not isinstance(raw, dict):
        return None
    if not (raw.get("value") or raw.get("normalized") or raw.get("raw")):
        return None
    try:
        return float(raw.get("confidence") or 0)
    except (TypeError, ValueError):
        return None


def _critical_field_keys(payload: dict[str, Any]) -> list[str]:
    doc_type = payload.get("document_type") or "invoice"
    keys = list(CRITICAL_BY_TYPE.get(doc_type, CRITICAL_BY_TYPE["invoice"]))
    # Legacy alias — extraction uses `total`, not `total_due`.
    if "total_due" in keys and "total" not in keys:
        keys = [k if k != "total_due" else "total" for k in keys]
    return list(dict.fromkeys(keys))


def _blocking_validation_errors(payload: dict[str, Any]) -> list[str]:
    errors = list(payload.get("validation_errors") or [])
    blocking: list[str] = []
    for err in errors:
        if any(err.startswith(f"{pfx}:") for pfx in _ROLLUP_MISMATCH_PREFIXES):
            continue
        if err in _ROLLUP_MISMATCH_PREFIXES:
            blocking.append(err)
            continue
        if err.startswith("missing_required_field:"):
            blocking.append(err)
        elif err == "financial_totals_inconsistent":
            blocking.append(err)
        elif err == "critical_field_llm_unverified":
            blocking.append(err)
        elif err.startswith("line_internal_inconsistent:"):
            blocking.append(err)
    if payload.get("processing_error"):
        blocking.append("processing_error")
    return list(dict.fromkeys(blocking))


def _scan_strict_auto_eligible(payload: dict[str, Any]) -> bool:
    """Allow scan automation only with strong multi-signal evidence (benchmark-tuned threshold)."""
    if not (payload.get("processing") or {}).get("scan_source"):
        return True
    fields = payload.get("fields") or {}
    if _blocking_validation_errors(payload):
        return False
    critical = _critical_field_keys(payload)
    confs: list[float] = []
    for key in critical:
        if key in ("tax",) and _field_confidence(fields, key) is None:
            continue
        fk = "invoice_number" if key == "document_number" and payload.get("document_type") == "invoice" else key
        c = _field_confidence(fields, fk if fk in fields or key != "document_number" else key)
        if c is None:
            return False
        basis = (fields.get(fk) or fields.get(key) or {}).get("confidence_basis")
        if basis not in _AUTO_READY_BASES:
            return False
        confs.append(float(c))
    if not confs or sum(confs) / len(confs) < 0.84:
        return False
    if len(payload.get("line_items") or []) < 1 and payload.get("document_type") == "invoice":
        return False
    return True


def assess_extraction_readiness(
    review_payload: dict[str, Any] | None,
    *,
    min_critical_confidence: float = DEFAULT_MIN_CRITICAL_CONFIDENCE,
) -> ReadinessAssessment:
    payload = dict(review_payload or {})
    enrich_review_payload_fields(payload)
    fields = payload.get("fields") or {}
    reasons: list[str] = []
    low: list[str] = []
    conf_map: dict[str, float] = {}

    doc_type = payload.get("document_type") or "invoice"
    if doc_type == "invoice":
        if not payload.get("line_items"):
            reasons.append("missing_line_items")
        for money_key in ("subtotal", "tax", "total"):
            if money_key not in _critical_field_keys(payload):
                continue
            if _field_confidence(fields, money_key) is None:
                reasons.append(f"missing_field:{money_key}")

    for key in _critical_field_keys(payload):
        if key in ("tax",) and not _field_confidence(fields, key):
            fv = fields.get(key) or {}
            if not (fv.get("value") or fv.get("normalized")):
                continue
        if key == "document_number" and payload.get("document_type") == "invoice":
            # Invoices use invoice_number in extraction output.
            if _field_confidence(fields, "invoice_number") is not None:
                key = "invoice_number"
        c = _field_confidence(fields, key)
        if c is None:
            reasons.append(f"missing_field:{key}")
            continue
        raw_val = str((fields.get(key) or {}).get("value") or (fields.get(key) or {}).get("normalized") or "").strip()
        if key in {"vendor", "invoice_number", "document_number", "po_reference"} and len(raw_val) < 3:
            reasons.append(f"degenerate_field:{key}")
            continue
        conf_map[key] = c
        basis = (fields.get(key) or {}).get("confidence_basis")
        if basis == "llm_unverified":
            reasons.append(f"llm_unverified_field:{key}")
            continue
        if basis not in _AUTO_READY_BASES:
            reasons.append(f"weak_evidence_basis:{key}")
            continue
        field_errors = (fields.get(key) or {}).get("validation_errors") or []
        if field_errors:
            reasons.append(f"field_validation:{key}")
            continue
        if basis == "validation_failed":
            reasons.append(f"validation_failed_basis:{key}")
            continue
        src = (fields.get(key) or {}).get("source")
        if not src or not (isinstance(src, dict) and (src.get("text_excerpt") or src.get("provider"))):
            reasons.append(f"missing_source_attribution:{key}")
            continue
        if c < min_critical_confidence:
            low.append(key)

    for err in _blocking_validation_errors(payload):
        reasons.append(f"validation:{err}")

    if (payload.get("processing") or {}).get("scan_source") and not _scan_strict_auto_eligible(payload):
        reasons.append("scan_default_review_required")

    if low:
        reasons.append(f"low_confidence_fields:{','.join(low)}")

    intervention = bool(reasons)
    return ReadinessAssessment(
        ready_for_approval_without_correction=not intervention,
        requires_human_intervention=intervention,
        reasons=reasons,
        critical_field_confidence=conf_map,
        low_confidence_fields=low,
        entity_blockers=[],
        reconciliation_blockers=[],
    )


def assess_entity_matching_readiness(
    entity_block: dict[str, Any] | None,
    *,
    min_auto_confidence: float = DEFAULT_MIN_ENTITY_AUTO_CONFIDENCE,
    require_line_matches: bool = True,
) -> list[str]:
    if not entity_block:
        return ["entity_matching_missing"]
    blockers: list[str] = []
    supplier = entity_block.get("supplier") or {}
    st = supplier.get("status")
    if st in {"unmatched", "out_of_catalog", "conflict"}:
        blockers.append(f"supplier_{st}")
    elif st == "ambiguous":
        blockers.append("supplier_ambiguous")
    elif st != "confident":
        blockers.append(f"supplier_{st or 'unknown'}")
    elif not supplier.get("auto_matched"):
        blockers.append("supplier_manual_match_required")
    elif supplier.get("auto_matched") and float(supplier.get("confidence") or 0) < min_auto_confidence:
        blockers.append("supplier_low_auto_confidence")
    if require_line_matches:
        for line in entity_block.get("line_items") or []:
            lst = line.get("status")
            idx = line.get("line_index")
            if lst in {"unmatched", "out_of_catalog", "conflict", "ambiguous"}:
                blockers.append(f"line_{idx}_{lst}")
            elif line.get("auto_matched") and float(line.get("confidence") or 0) < min_auto_confidence:
                blockers.append(f"line_{idx}_low_auto_confidence")
    return blockers


def assess_reconciliation_readiness(reconciliation_block: dict[str, Any] | None) -> list[str]:
    if not reconciliation_block:
        return ["reconciliation_missing"]
    blockers: list[str] = []
    outcome = reconciliation_block.get("outcome")
    if outcome not in {"passed", "warning"}:
        blockers.append(f"reconciliation_outcome:{outcome or 'none'}")
    if reconciliation_block.get("critical_exception_count", 0) > 0:
        blockers.append("reconciliation_critical_exceptions")
    # A price that differs from the purchase order has no recorded explanation: a person decides.
    if "price_discrepancy" in (reconciliation_block.get("exception_reasons") or []):
        blockers.append(PRICE_DISCREPANCY_BLOCKER)
    return blockers


def assess_approval_readiness(
    review_payload: dict[str, Any] | None,
    *,
    min_critical_confidence: float = DEFAULT_MIN_CRITICAL_CONFIDENCE,
    min_entity_auto_confidence: float = DEFAULT_MIN_ENTITY_AUTO_CONFIDENCE,
    require_reconciliation: bool = False,
    require_line_entity_matches: bool = True,
) -> ReadinessAssessment:
    ext = assess_extraction_readiness(review_payload, min_critical_confidence=min_critical_confidence)
    em = (review_payload or {}).get("entity_matching") or {}
    entity_blockers = assess_entity_matching_readiness(
        em,
        min_auto_confidence=min_entity_auto_confidence,
        require_line_matches=require_line_entity_matches,
    )
    recon_blockers: list[str] = []
    recon_block = (review_payload or {}).get("reconciliation")
    if require_reconciliation or recon_block:
        recon_blockers = assess_reconciliation_readiness(recon_block)
    reasons = list(ext.reasons) + entity_blockers + recon_blockers
    intervention = bool(reasons)
    return ReadinessAssessment(
        ready_for_approval_without_correction=not intervention,
        requires_human_intervention=intervention,
        reasons=reasons,
        critical_field_confidence=ext.critical_field_confidence,
        low_confidence_fields=ext.low_confidence_fields,
        entity_blockers=entity_blockers,
        reconciliation_blockers=recon_blockers,
    )