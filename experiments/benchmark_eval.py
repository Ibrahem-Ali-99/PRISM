"""Shared benchmark evaluation helpers — production matcher only (no ground-truth oracles)."""

from __future__ import annotations

import json
import re
from pathlib import Path

from prism_intelligence.calibration import assess_approval_readiness
from prism_intelligence.evaluation import CRITICAL_BY_TYPE, normalize_scalar, values_match
from prism_intelligence.matching import HybridMatcher
from prism_intelligence.matching.normalize import normalize_identifier, normalize_sku, normalize_text
from prism_intelligence.matching.types import CatalogProduct, CatalogSupplier, EntityQuery

ROOT = Path(__file__).resolve().parents[1]
MATCH_MANIFEST = ROOT / "benchmarks" / "matching" / "manifest.json"
BENCHMARK_TENANT = "tenant_benchmark"


def load_production_matcher(*, frozen: dict | None = None) -> HybridMatcher:
    manifest_path = MATCH_MANIFEST
    if frozen:
        rel = (frozen.get("entity_matching") or {}).get("manifest_path")
        if rel:
            manifest_path = ROOT / rel
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    suppliers = [
        CatalogSupplier(
            id=s["id"],
            tenant_id=s["tenant_id"],
            name=s["name"],
            normalized_name=normalize_text(s["name"]),
            aliases=s.get("aliases", []),
        )
        for s in data["catalog"]["suppliers"]
    ]
    products = [
        CatalogProduct(
            id=p["id"],
            tenant_id=p["tenant_id"],
            name=p["name"],
            sku=p.get("sku"),
            normalized_sku=normalize_sku(p.get("sku")),
            mpn=p.get("mpn"),
            normalized_mpn=normalize_identifier(p.get("mpn")),
            uom=p.get("uom"),
            specs=p.get("specs", {}),
            supplier_ids=p.get("supplier_ids", []),
            supplier_skus=p.get("supplier_skus", {}),
            aliases=p.get("aliases", []),
        )
        for p in data["catalog"]["products"]
    ]
    enable_sem = False
    if frozen:
        enable_sem = frozen.get("entity_matching", {}).get("enable_semantic", False)
    return HybridMatcher(suppliers, products, enable_semantic=enable_sem)


def entity_matching_block(payload: dict, matcher: HybridMatcher) -> dict:
    """Mirror production entity_resolution matching (no manifest oracles)."""
    fields = payload.get("fields") or {}
    vendor_fv = fields.get("vendor") or {}
    vendor_text = vendor_fv.get("normalized") or vendor_fv.get("value") or vendor_fv.get("raw") or ""
    supplier_result = matcher.match_supplier(
        EntityQuery(tenant_id=BENCHMARK_TENANT, raw_text=vendor_text)
    )
    line_matches = []
    for idx, row in enumerate(payload.get("line_items") or []):
        sku = row.get("sku") or ""
        desc = row.get("description") or ""
        raw = sku or desc
        product_result = matcher.match_product(
            EntityQuery(
                tenant_id=BENCHMARK_TENANT,
                raw_text=raw,
                sku=sku,
                supplier_id=supplier_result.selected_id,
                supplier_name=vendor_text,
            )
        )
        line_matches.append(
            {
                "line_index": idx,
                "status": product_result.status.value,
                "auto_matched": product_result.auto_matched,
                "confidence": product_result.confidence,
            }
        )
    return {
        "supplier": {
            "status": supplier_result.status.value,
            "auto_matched": supplier_result.auto_matched,
            "confidence": supplier_result.confidence,
            "selected_id": supplier_result.selected_id,
        },
        "line_items": line_matches,
    }


def critical_fields_correct(truth: dict, pred: dict) -> bool:
    doc_type = truth.get("document_type")
    keys = CRITICAL_BY_TYPE.get(doc_type or "", ["vendor", "document_number", "total"])
    fields = pred.get("fields") or {}
    for key in keys:
        tv = truth.get(key)
        if key == "document_number":
            tv = tv or truth.get("invoice_number")
        if tv is None:
            continue
        fk = "invoice_number" if key == "document_number" and pred.get("document_type") == "invoice" else key
        raw = fields.get(fk)
        pv = raw.get("value") if isinstance(raw, dict) else raw
        if not values_match(key, normalize_scalar(key, pv), normalize_scalar(key, tv)):
            return False
    return True


def operational_eligibility(payload: dict, truth: dict, *, matcher: HybridMatcher) -> bool:
    """Operationally eligible invoice: predicted invoice + production supplier auto-match (no ground truth)."""
    del truth
    if payload.get("document_type") != "invoice":
        return False
    em = entity_matching_block(payload, matcher)
    supplier = em.get("supplier") or {}
    return supplier.get("status") == "confident" and bool(supplier.get("auto_matched"))


def readiness_outcome(
    entry: dict,
    truth: dict,
    pred: dict,
    matcher: HybridMatcher,
    *,
    min_conf: float,
    min_entity: float,
    require_line_entity_matches: bool,
    require_reconciliation: bool = False,
) -> dict:
    pred = dict(pred)
    pred["entity_matching"] = entity_matching_block(pred, matcher)
    readiness = assess_approval_readiness(
        pred,
        min_critical_confidence=min_conf,
        min_entity_auto_confidence=min_entity,
        require_line_entity_matches=require_line_entity_matches,
        require_reconciliation=require_reconciliation,
    )
    crit_ok = critical_fields_correct(truth, pred)
    op_eligible = operational_eligibility(pred, truth, matcher=matcher)
    ready = readiness.ready_for_approval_without_correction
    if ready and crit_ok:
        bucket = "correct_auto_ready"
    elif ready and not crit_ok:
        bucket = "incorrect_auto_ready"
    elif not ready and crit_ok:
        bucket = "unnecessary_manual_review"
    else:
        bucket = "correct_manual_review"
    return {
        "path": entry.get("path"),
        "bucket": bucket,
        "crit_ok": crit_ok,
        "operationally_eligible": op_eligible,
        "readiness_reasons": readiness.reasons,
        "pred": pred,
    }