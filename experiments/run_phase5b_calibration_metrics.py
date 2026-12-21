"""Phase 5B approval readiness — threshold sweep on calibration, report on dev+cal."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from experiments.benchmark_eval import critical_fields_correct, entity_matching_block, load_production_matcher
from prism_intelligence.calibration import assess_approval_readiness, assess_extraction_readiness
from prism_intelligence.pipeline import run_hybrid_extraction

SUITE = ROOT / "benchmarks" / "suite"
MANIFEST = SUITE / "manifest.json"
FROZEN = ROOT / "experiments" / "phase5b_frozen_config.json"
OUT = ROOT / "experiments" / "output" / "phase5b_calibration_metrics.json"


def _evaluate_cached(
    cached: list[tuple[dict, dict, dict]],
    matcher,
    min_conf: float,
    min_entity: float,
    *,
    require_line_entity_matches: bool,
) -> dict:
    auto_ready = manual = incorrect = correct = missed = 0
    eligible = 0
    eligible_auto = 0
    for entry, truth, pred in cached:
        pred = dict(pred)
        crit_ok = critical_fields_correct(truth, pred)
        pred["entity_matching"] = entity_matching_block(pred, matcher)
        supplier_ok = (pred.get("entity_matching") or {}).get("supplier", {}).get("status") in {
            "confident",
        }
        is_invoice = truth.get("document_type") == "invoice"
        is_eligible = is_invoice and crit_ok and supplier_ok
        if is_eligible:
            eligible += 1
        readiness = assess_approval_readiness(
            pred,
            min_critical_confidence=min_conf,
            min_entity_auto_confidence=min_entity,
            require_line_entity_matches=require_line_entity_matches,
        )
        if readiness.ready_for_approval_without_correction:
            auto_ready += 1
            if is_eligible:
                eligible_auto += 1
            if crit_ok:
                correct += 1
            else:
                incorrect += 1
        else:
            manual += 1
            if crit_ok:
                missed += 1
    n = len(cached) or 1
    return {
        "n_documents": len(cached),
        "n_eligible_invoices_critical_correct": eligible,
        "auto_ready_rate_all": round(auto_ready / n, 4),
        "manual_review_rate_all": round(manual / n, 4),
        "auto_ready_rate_eligible": round(eligible_auto / eligible, 4) if eligible else None,
        "eligible_auto_ready_count": eligible_auto,
        "incorrect_automatic_acceptance": incorrect,
        "correct_automatic_acceptance": correct,
        "missed_auto_when_extracted_correctly": missed,
    }


def main() -> None:
    frozen = json.loads(FROZEN.read_text(encoding="utf-8"))
    cal_cfg = frozen.get("calibration", {})
    min_conf = float(cal_cfg.get("min_critical_field_confidence", 0.72))
    min_entity = float(cal_cfg.get("min_entity_auto_confidence", 0.92))
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    dev = [d for d in manifest["documents"] if d["split"] == "development"]
    cal = [d for d in manifest["documents"] if d["split"] == "calibration"]
    all_dc = dev + cal
    frozen_early = json.loads(FROZEN.read_text(encoding="utf-8"))
    matcher = load_production_matcher(frozen=frozen_early)
    require_lines = bool(cal_cfg.get("require_line_entity_match_for_auto_ready", True))

    cached: list[tuple[dict, dict, dict]] = []
    for entry in all_dc:
        pred = run_hybrid_extraction(SUITE / entry["path"]).to_review_payload(extraction_version=1)
        cached.append((entry, entry["ground_truth"], pred))

    cal_cached = [row for row in cached if row[0]["split"] == "calibration"]
    sweep: list[dict] = []
    for thr in (0.70, 0.72, 0.74, 0.75):
        row = _evaluate_cached(cal_cached, matcher, thr, min_entity, require_line_entity_matches=require_lines)
        row["min_critical_field_confidence"] = thr
        sweep.append(row)

    safe = [r for r in sweep if r["incorrect_automatic_acceptance"] == 0 and (r["auto_ready_rate_eligible"] or 0) >= 0.5]
    ext_sweep: list[dict] = []
    payload = {
        "cohort": "development+calibration",
        "frozen_threshold": min_conf,
        "threshold_sweep_calibration_only": sweep,
        "conservative_pick": safe[0] if safe else None,
        "before_phase5b_note": "Phase 5 manual_review_rate was 1.0 due to total_due gate + blanket needs_review on advisory validation.",
    }
    for thr in (0.72, 0.74, 0.76, 0.78, 0.8, 0.82):
        auto_ready = manual = incorrect = 0
        for _entry, truth, pred in cached:
            r = assess_extraction_readiness(pred, min_critical_confidence=thr)
            crit_ok = critical_fields_correct(truth, pred)
            if r.ready_for_approval_without_correction:
                auto_ready += 1
                if not crit_ok:
                    incorrect += 1
            else:
                manual += 1
        n = len(cached) or 1
        ext_sweep.append(
            {
                "min_critical_field_confidence": thr,
                "auto_ready_rate": round(auto_ready / n, 4),
                "manual_review_rate": round(manual / n, 4),
                "incorrect_automatic_acceptance": incorrect,
            }
        )
    safe_ext = [r for r in ext_sweep if r["incorrect_automatic_acceptance"] == 0]
    best_ext = max(safe_ext, key=lambda r: r["auto_ready_rate"], default=None)
    if not best_ext:
        best_ext = min(ext_sweep, key=lambda r: r["incorrect_automatic_acceptance"])
    if best_ext and best_ext["min_critical_field_confidence"] != min_conf:
        min_conf = best_ext["min_critical_field_confidence"]
        frozen["calibration"]["min_critical_field_confidence"] = min_conf
        FROZEN.write_text(json.dumps(frozen, indent=2), encoding="utf-8")
    payload["extraction_threshold_sweep"] = ext_sweep
    payload["extraction_only_all_documents"] = best_ext or ext_sweep[0]
    payload["phase5b_all_documents"] = _evaluate_cached(
        cached, matcher, min_conf, min_entity, require_line_entity_matches=require_lines
    )
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(json.dumps(payload, indent=2))


if __name__ == "__main__":
    main()