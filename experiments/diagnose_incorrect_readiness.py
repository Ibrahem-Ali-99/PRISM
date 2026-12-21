"""List incorrect automatic readiness cases with per-field failure attribution."""

from __future__ import annotations

import json
from pathlib import Path

from experiments.run_phase5b_calibration_metrics import (
    MATCH_MANIFEST,
    SUITE,
    _critical_correct,
    _entity_block,
    _load_matcher,
)
from prism_intelligence.calibration import assess_approval_readiness
from prism_intelligence.evaluation import CRITICAL_BY_TYPE, normalize_scalar, values_match
from prism_intelligence.pipeline import run_hybrid_extraction

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = SUITE / "manifest.json"
FROZEN = ROOT / "experiments" / "phase5b_frozen_config.json"
OUT = ROOT / "experiments" / "output" / "phase5c_incorrect_readiness_audit.json"


def _field_errors(truth: dict, pred: dict) -> list[dict]:
    doc_type = truth.get("document_type")
    keys = CRITICAL_BY_TYPE.get(doc_type or "", [])
    fields = pred.get("fields") or {}
    errs = []
    for key in keys:
        tv = truth.get(key)
        if key == "document_number":
            tv = tv or truth.get("invoice_number")
        if tv is None:
            continue
        fk = "invoice_number" if key == "document_number" and doc_type == "invoice" else key
        raw = fields.get(fk) or {}
        pv = raw.get("value") if isinstance(raw, dict) else raw
        if not values_match(key, normalize_scalar(key, pv), normalize_scalar(key, tv)):
            errs.append(
                {
                    "field": fk,
                    "expected": tv,
                    "got": pv,
                    "confidence": raw.get("confidence") if isinstance(raw, dict) else None,
                    "basis": raw.get("confidence_basis") if isinstance(raw, dict) else None,
                }
            )
    return errs


def main() -> None:
    frozen = json.loads(FROZEN.read_text(encoding="utf-8"))
    cal = frozen.get("calibration", {})
    min_conf = float(cal.get("min_critical_field_confidence", 0.72))
    min_entity = float(cal.get("min_entity_auto_confidence", 0.92))
    require_lines = bool(cal.get("require_line_entity_match_for_auto_ready", True))
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    cohort = [d for d in manifest["documents"] if d["split"] in {"development", "calibration"}]
    matcher = _load_matcher()
    incorrect = []
    for entry in cohort:
        pred = run_hybrid_extraction(SUITE / entry["path"]).to_review_payload(extraction_version=1)
        truth = entry["ground_truth"]
        pred = dict(pred)
        pred["entity_matching"] = _entity_block(entry, pred, matcher)
        readiness = assess_approval_readiness(
            pred,
            min_critical_confidence=min_conf,
            min_entity_auto_confidence=min_entity,
            require_line_entity_matches=require_lines,
        )
        if readiness.ready_for_approval_without_correction and not _critical_correct(truth, pred):
            incorrect.append(
                {
                    "path": entry["path"],
                    "document_type": truth.get("document_type"),
                    "format": entry.get("format"),
                    "flags": entry.get("flags"),
                    "readiness_reasons": readiness.reasons,
                    "validation_errors": pred.get("validation_errors"),
                    "field_errors": _field_errors(truth, pred),
                    "entity_supplier": pred.get("entity_matching", {}).get("supplier"),
                    "line_item_count": len(pred.get("line_items") or []),
                }
            )
    payload = {"n_incorrect": len(incorrect), "cases": incorrect}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(json.dumps(payload, indent=2))


if __name__ == "__main__":
    main()