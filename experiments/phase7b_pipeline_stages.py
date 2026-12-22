"""Production-aligned stage labels for Phase 7B failure diagnosis."""

from __future__ import annotations

from typing import Any

from prism_intelligence.calibration import (
    assess_approval_readiness,
    assess_entity_matching_readiness,
    assess_extraction_readiness,
    assess_reconciliation_readiness,
)


def diagnose_stages(
    pred: dict,
    *,
    min_critical_confidence: float = 0.75,
    min_entity_auto_confidence: float = 0.92,
    require_line_entity_matches: bool = False,
    require_reconciliation: bool = False,
) -> dict[str, Any]:
    doc_type = pred.get("document_type")
    ext = assess_extraction_readiness(pred, min_critical_confidence=min_critical_confidence)
    em = pred.get("entity_matching") or {}
    entity_blockers = assess_entity_matching_readiness(
        em,
        min_auto_confidence=min_entity_auto_confidence,
        require_line_matches=require_line_entity_matches,
    )
    recon = pred.get("reconciliation")
    recon_blockers = (
        assess_reconciliation_readiness(recon)
        if require_reconciliation or recon
        else (["reconciliation_context_absent_in_eval"] if require_reconciliation else [])
    )
    approval = assess_approval_readiness(
        pred,
        min_critical_confidence=min_critical_confidence,
        min_entity_auto_confidence=min_entity_auto_confidence,
        require_line_entity_matches=require_line_entity_matches,
        require_reconciliation=require_reconciliation,
    )

    stages: list[dict[str, Any]] = []

    stages.append(
        {
            "stage": "classification",
            "ok": doc_type not in {None, "", "unknown", "ambiguous"},
            "detail": {"document_type": doc_type, "confidence": pred.get("classification_confidence")},
        }
    )

    extraction_blockers = [r for r in ext.reasons if r.startswith(("missing_field:", "degenerate_field:", "weak_evidence"))]
    source_blockers = [r for r in ext.reasons if "missing_source_attribution" in r or "weak_evidence_basis" in r]
    stages.append(
        {
            "stage": "critical_field_extraction",
            "ok": not extraction_blockers,
            "detail": {"blockers": extraction_blockers, "low_confidence": ext.low_confidence_fields},
        }
    )
    stages.append(
        {
            "stage": "source_attribution",
            "ok": not source_blockers,
            "detail": {"blockers": source_blockers},
        }
    )

    supplier = em.get("supplier") or {}
    stages.append(
        {
            "stage": "supplier_matching",
            "ok": supplier.get("status") == "confident" and bool(supplier.get("auto_matched")),
            "detail": {"supplier": supplier, "blockers": [b for b in entity_blockers if b.startswith("supplier_")]},
        }
    )

    line_blockers = [b for b in entity_blockers if b.startswith("line_")]
    stages.append(
        {
            "stage": "product_matching",
            "ok": not line_blockers if require_line_entity_matches else True,
            "detail": {"line_blockers": line_blockers, "line_items": em.get("line_items") or []},
        }
    )

    po_ref = (pred.get("fields") or {}).get("po_reference") or (pred.get("fields") or {}).get("po_number")
    stages.append(
        {
            "stage": "purchase_order_and_receipt_resolution",
            "ok": recon is not None or not require_reconciliation,
            "detail": {
                "po_field_present": bool(po_ref),
                "reconciliation_in_payload": recon is not None,
                "note": "Eval harness does not seed tenant PO/GRN DB rows unless reconciliation block present.",
            },
        }
    )

    fin_blockers = [r for r in ext.reasons if r.startswith("validation:")]
    stages.append(
        {
            "stage": "financial_validation",
            "ok": not fin_blockers,
            "detail": {"blockers": fin_blockers, "validation_errors": pred.get("validation_errors") or []},
        }
    )

    stages.append(
        {
            "stage": "reconciliation",
            "ok": not recon_blockers or recon_blockers == ["reconciliation_context_absent_in_eval"],
            "detail": {"blockers": recon_blockers},
        }
    )

    stages.append(
        {
            "stage": "approval_readiness",
            "ok": approval.ready_for_approval_without_correction,
            "detail": {"blockers": approval.reasons},
        }
    )

    first_blocking = None
    for row in stages:
        if row["stage"] == "product_matching" and not require_line_entity_matches and not row["detail"].get("line_blockers"):
            continue
        if row["stage"] == "purchase_order_and_receipt_resolution":
            continue
        if row["stage"] == "reconciliation" and not require_reconciliation:
            continue
        if not row["ok"]:
            first_blocking = row["stage"]
            break

    return {
        "stages": stages,
        "first_blocking_stage": first_blocking,
        "approval_ready": approval.ready_for_approval_without_correction,
        "readiness_bucket_hint": "auto" if approval.ready_for_approval_without_correction else "manual",
    }