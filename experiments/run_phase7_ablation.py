"""Controlled Phase 7 ablation on dev+cal readiness cohort."""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from experiments.benchmark_eval import load_production_matcher, readiness_outcome
from prism_intelligence.evaluation import aggregate_scores as agg_scores, score_document
from prism_intelligence.pipeline import run_hybrid_extraction

SUITE = ROOT / "benchmarks" / "suite"
MANIFEST = SUITE / "manifest.json"
FROZEN = ROOT / "experiments" / "phase7_frozen_config.json"
OUT = ROOT / "experiments" / "output" / "phase7_ablation.json"

VARIANTS = {
    "baseline_flags_off": {"PRISM_FINANCIAL_RECOVERY": "0", "PRISM_TABLE_EXTRACT": "0"},
    "financial_recovery_only": {"PRISM_FINANCIAL_RECOVERY": "1", "PRISM_TABLE_EXTRACT": "0"},
    "table_extract_only": {"PRISM_FINANCIAL_RECOVERY": "0", "PRISM_TABLE_EXTRACT": "1"},
    "combined": {"PRISM_FINANCIAL_RECOVERY": "1", "PRISM_TABLE_EXTRACT": "1"},
}


def _eval_variant(name: str, env: dict, cohort: list, matcher, cal: dict) -> dict:
    for key in ("PRISM_FINANCIAL_RECOVERY", "PRISM_TABLE_EXTRACT"):
        if key in env:
            os.environ[key] = env[key]
    buckets = {"correct_auto_ready": 0, "incorrect_auto_ready": 0, "unnecessary_manual_review": 0, "correct_manual_review": 0}
    op_eligible = op_auto = 0
    scores = []
    t0 = time.perf_counter()
    for entry in cohort:
        pred = run_hybrid_extraction(SUITE / entry["path"]).to_review_payload(extraction_version=1)
        row = readiness_outcome(
            entry,
            entry["ground_truth"],
            pred,
            matcher,
            min_conf=float(cal.get("min_critical_field_confidence", 0.75)),
            min_entity=float(cal.get("min_entity_auto_confidence", 0.92)),
            require_line_entity_matches=bool(cal.get("require_line_entity_matches_for_auto_ready", False)),
            require_reconciliation=bool(cal.get("requires_reconciliation_for_auto_ready", False)),
        )
        buckets[row["bucket"]] = buckets.get(row["bucket"], 0) + 1
        if row["operationally_eligible"]:
            op_eligible += 1
            if row["bucket"] == "correct_auto_ready":
                op_auto += 1
        scores.append(
            score_document(
                doc_id=entry["id"],
                pred=pred,
                truth=entry["ground_truth"],
                failed=False,
                latency_ms=0,
            )
        )
    agg = agg_scores(scores)
    n = len(cohort) or 1
    return {
        "variant": name,
        "env": env,
        "seconds": round(time.perf_counter() - t0, 1),
        "readiness": {
            **buckets,
            "automation_coverage_all": round(buckets.get("correct_auto_ready", 0) / n, 4),
            "incorrect_automatic_readiness": buckets.get("incorrect_auto_ready", 0),
            "operationally_eligible_invoices": op_eligible,
            "automation_coverage_eligible": round(op_auto / op_eligible, 4) if op_eligible else None,
        },
        "critical_field_f1": agg["critical_field_f1"],
        "line_cell_f1": agg["line_cell_f1"],
        "mean_latency_ms": agg["mean_latency_ms"],
    }


def main() -> None:
    frozen = json.loads(FROZEN.read_text(encoding="utf-8"))
    cal = frozen.get("calibration", {})
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    cohort = [d for d in manifest["documents"] if d["split"] in {"development", "calibration"}]
    matcher = load_production_matcher(frozen=frozen)
    results = [_eval_variant(name, env, cohort, matcher, cal) for name, env in VARIANTS.items()]
    payload = {"cohort": "development+calibration", "n": len(cohort), "variants": results}
    OUT.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(json.dumps(payload, indent=2))


if __name__ == "__main__":
    main()