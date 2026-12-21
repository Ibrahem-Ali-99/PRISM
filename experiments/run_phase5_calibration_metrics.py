"""Measure calibration gates on development extraction payloads (not held-out tuning)."""

from __future__ import annotations

import json
import time
from pathlib import Path

from prism_intelligence.calibration import assess_extraction_readiness
from prism_intelligence.evaluation import CRITICAL_BY_TYPE, values_match, normalize_scalar
from prism_intelligence.pipeline import run_hybrid_extraction

ROOT = Path(__file__).resolve().parents[1]
SUITE = ROOT / "benchmarks" / "suite"
MANIFEST = SUITE / "manifest.json"
OUT = ROOT / "experiments" / "output" / "phase5_calibration_metrics.json"
FROZEN = ROOT / "experiments" / "phase5_frozen_config.json"


def _critical_correct(truth: dict, pred: dict) -> bool:
    doc_type = truth.get("document_type")
    keys = CRITICAL_BY_TYPE.get(doc_type or "", ["vendor", "document_number", "total"])
    for key in keys:
        tv = truth.get("header", {}).get(key) if isinstance(truth.get("header"), dict) else truth.get(key)
        if key == "document_number":
            tv = tv or truth.get("invoice_number")
        fields = pred.get("fields") or {}
        raw = fields.get("invoice_number" if key == "document_number" else key)
        pv = raw.get("value") if isinstance(raw, dict) else raw
        if tv is None:
            continue
        if not values_match(key, normalize_scalar(key, pv), normalize_scalar(key, tv)):
            return False
    return True


def main() -> None:
    frozen = json.loads(FROZEN.read_text(encoding="utf-8")) if FROZEN.is_file() else {}
    min_conf = float(frozen.get("calibration", {}).get("min_critical_field_confidence", 0.75))
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    cohort = [d for d in manifest["documents"] if d["split"] in {"development", "calibration"}]
    auto_ready = 0
    manual = 0
    incorrect_auto_accept = 0
    correct_auto_accept = 0
    missed_auto = 0
    field_errors = 0
    field_total = 0
    for entry in cohort:
        path = SUITE / entry["path"]
        truth = entry["ground_truth"]
        rep = run_hybrid_extraction(path)
        pred = rep.to_review_payload(extraction_version=1)
        readiness = assess_extraction_readiness(pred, min_critical_confidence=min_conf)
        crit_ok = _critical_correct(truth, pred)
        if readiness.ready_for_approval_without_correction:
            auto_ready += 1
            if crit_ok:
                correct_auto_accept += 1
            else:
                incorrect_auto_accept += 1
        else:
            manual += 1
            if crit_ok:
                missed_auto += 1
        keys = CRITICAL_BY_TYPE.get(truth.get("document_type") or "", [])
        field_total += len(keys)
        if not crit_ok:
            field_errors += 1
    n = len(cohort) or 1
    payload = {
        "cohort": "development+calibration",
        "n_documents": len(cohort),
        "min_critical_field_confidence": min_conf,
        "manual_review_rate": round(manual / n, 4),
        "auto_ready_rate": round(auto_ready / n, 4),
        "incorrect_automatic_acceptance": incorrect_auto_accept,
        "correct_automatic_acceptance": correct_auto_accept,
        "missed_auto_when_extracted_correctly": missed_auto,
        "documents_with_any_critical_error": field_errors,
        "coverage_note": "Extraction-only readiness; entity matching and reconciliation gates are applied in the worker pipeline.",
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(json.dumps(payload, indent=2))


if __name__ == "__main__":
    main()