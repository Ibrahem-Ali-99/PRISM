"""Phase 5C readiness integrity — four-way bucket counts, no ground-truth oracles."""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from experiments.benchmark_eval import critical_fields_correct, load_production_matcher, readiness_outcome
from prism_intelligence.pipeline import run_hybrid_extraction

SUITE = ROOT / "benchmarks" / "suite"
MANIFEST = SUITE / "manifest.json"
FROZEN = ROOT / "experiments" / "phase5c_frozen_config.json"
OUT = ROOT / "experiments" / "output" / "phase5c_readiness_evaluation.json"
AUDIT = ROOT / "experiments" / "output" / "phase5c_incorrect_readiness_audit.json"


def main() -> None:
    frozen = json.loads(FROZEN.read_text(encoding="utf-8")) if FROZEN.is_file() else {}
    cal = frozen.get("calibration", {})
    min_conf = float(cal.get("min_critical_field_confidence", 0.75))
    min_entity = float(cal.get("min_entity_auto_confidence", 0.92))
    require_lines = bool(cal.get("require_line_entity_matches_for_auto_ready", True))
    require_recon = bool(cal.get("requires_reconciliation_for_auto_ready", True))
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    cohort = [d for d in manifest["documents"] if d["split"] in {"development", "calibration"}]
    matcher = load_production_matcher(frozen=frozen)
    buckets = Counter()
    op_eligible = 0
    op_auto = 0
    incorrect_cases: list[dict] = []
    for entry in cohort:
        pred = run_hybrid_extraction(SUITE / entry["path"]).to_review_payload(extraction_version=1)
        truth = entry["ground_truth"]
        row = readiness_outcome(
            entry,
            truth,
            pred,
            matcher,
            min_conf=min_conf,
            min_entity=min_entity,
            require_line_entity_matches=require_lines,
            require_reconciliation=require_recon,
        )
        buckets[row["bucket"]] += 1
        if row["operationally_eligible"]:
            op_eligible += 1
            if row["bucket"] == "correct_auto_ready":
                op_auto += 1
        if row["bucket"] == "incorrect_auto_ready":
            incorrect_cases.append(
                {
                    "path": row["path"],
                    "reasons": row["readiness_reasons"],
                    "field_errors": _field_diff(truth, row["pred"]),
                }
            )
    n = len(cohort) or 1
    payload = {
        "cohort": "development+calibration",
        "frozen_config": frozen,
        "n_documents": len(cohort),
        "buckets": dict(buckets),
        "automation_coverage_all": round((buckets["correct_auto_ready"]) / n, 4),
        "incorrect_automatic_readiness": buckets["incorrect_auto_ready"],
        "unnecessary_manual_review": buckets["unnecessary_manual_review"],
        "correct_manual_review": buckets["correct_manual_review"],
        "operationally_eligible_invoices": op_eligible,
        "automation_coverage_eligible": round(op_auto / op_eligible, 4) if op_eligible else None,
        "incorrect_cases": incorrect_cases,
        "note": "Production HybridMatcher only; eligibility uses auto_matched supplier, not ground truth.",
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    AUDIT.write_text(json.dumps({"n_incorrect": len(incorrect_cases), "cases": incorrect_cases}, indent=2), encoding="utf-8")
    print(json.dumps(payload, indent=2))


def _field_diff(truth: dict, pred: dict) -> list[dict]:
    from prism_intelligence.evaluation import CRITICAL_BY_TYPE, normalize_scalar, values_match

    errors = []
    fields = pred.get("fields") or {}
    doc_type = truth.get("document_type")
    for key in CRITICAL_BY_TYPE.get(doc_type or "", []):
        tv = truth.get(key)
        if key == "document_number":
            tv = tv or truth.get("invoice_number")
        if tv is None:
            continue
        fk = "invoice_number" if key == "document_number" and doc_type == "invoice" else key
        raw = fields.get(fk) or {}
        pv = raw.get("value") if isinstance(raw, dict) else raw
        if not values_match(key, normalize_scalar(key, pv), normalize_scalar(key, tv)):
            errors.append({"field": fk, "expected": tv, "got": pv, "basis": raw.get("confidence_basis")})
    return errors


if __name__ == "__main__":
    main()