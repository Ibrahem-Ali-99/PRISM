"""Readiness on Phase 7 entity-eval partitions (catalog-backed eligible invoices)."""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from experiments.benchmark_eval import load_production_matcher, readiness_outcome
from prism_intelligence.evaluation import aggregate_scores, score_document
from prism_intelligence.pipeline import run_hybrid_extraction

DOC_MANIFEST = ROOT / "benchmarks" / "phase7_entity_eval" / "document_manifest.json"
FROZEN = ROOT / "experiments" / "phase7_frozen_config.json"
OUT = ROOT / "experiments" / "output" / "phase7_entity_eval_readiness.json"


def _resolve_path(rel: str) -> Path:
    return (ROOT / "benchmarks" / "phase7_entity_eval" / rel).resolve()


def main() -> None:
    frozen = json.loads(FROZEN.read_text(encoding="utf-8"))
    cal = frozen.get("calibration", {})
    manifest = json.loads(DOC_MANIFEST.read_text(encoding="utf-8"))
    matcher = load_production_matcher(frozen=frozen)
    by_split: dict[str, list] = {}
    for doc in manifest["documents"]:
        by_split.setdefault(doc["split"], []).append(doc)
    report: dict = {"frozen_config": frozen.get("phase"), "partitions": {}}
    for split, docs in by_split.items():
        scores = []
        buckets = Counter()
        op_eligible = op_auto = 0
        for doc in docs:
            path = _resolve_path(doc["path"])
            pred = run_hybrid_extraction(path).to_review_payload(extraction_version=1)
            truth = {"document_type": "invoice"}  # eligibility does not use GT
            entry = {"path": doc["path"], "ground_truth": truth}
            row = readiness_outcome(
                entry,
                truth,
                pred,
                matcher,
                min_conf=float(cal.get("min_critical_field_confidence", 0.75)),
                min_entity=float(cal.get("min_entity_auto_confidence", 0.92)),
                require_line_entity_matches=bool(cal.get("require_line_entity_matches_for_auto_ready", False)),
                require_reconciliation=bool(cal.get("requires_reconciliation_for_auto_ready", False)),
            )
            buckets[row["bucket"]] += 1
            if row["operationally_eligible"]:
                op_eligible += 1
                if row["bucket"] == "correct_auto_ready":
                    op_auto += 1
        n = len(docs) or 1
        report["partitions"][split] = {
            "n_documents": len(docs),
            "readiness_buckets": dict(buckets),
            "automation_coverage_all": round(buckets.get("correct_auto_ready", 0) / n, 4),
            "incorrect_automatic_readiness": buckets.get("incorrect_auto_ready", 0),
            "operationally_eligible_invoices": op_eligible,
            "automation_coverage_eligible": round(op_auto / op_eligible, 4) if op_eligible else None,
        }
    OUT.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()