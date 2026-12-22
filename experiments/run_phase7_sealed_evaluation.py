"""Phase 7 sealed extraction + readiness snapshot — benchmarks/phase7_sealed/, PRISM_EVAL_PHASE7=1."""

from __future__ import annotations

import json
import os
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from experiments.benchmark_eval import load_production_matcher, readiness_outcome
from prism_intelligence.evaluation import aggregate_scores, score_document
from prism_intelligence.matching.evaluation import wilson_ci
from prism_intelligence.pipeline import run_hybrid_extraction

FROZEN = ROOT / "experiments" / "phase7_frozen_config.json"
OUT = ROOT / "experiments" / "output" / "phase7_sealed_evaluation.json"
MANIFEST = ROOT / "benchmarks" / "phase7_sealed" / "manifest.json"
SUITE = ROOT / "benchmarks" / "phase7_sealed"


def main() -> None:
    if os.environ.get("PRISM_EVAL_PHASE7") != "1":
        raise SystemExit("Set PRISM_EVAL_PHASE7=1 to run independent Phase 7 sealed cohort.")
    frozen = json.loads(FROZEN.read_text(encoding="utf-8"))
    cal = frozen.get("calibration", {})
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    docs = manifest["documents"]
    matcher = load_production_matcher(frozen=frozen)
    rows = []
    buckets = Counter()
    op_eligible = op_auto = 0
    for entry in docs:
        path = SUITE / entry["path"]
        truth = entry["ground_truth"]
        t0 = time.perf_counter()
        failed = False
        try:
            rep = run_hybrid_extraction(path)
            pred = rep.to_review_payload(extraction_version=1)
            latency = rep.processing.latency_ms or (time.perf_counter() - t0) * 1000
        except Exception as exc:  # noqa: BLE001
            pred = {"fields": {}, "line_items": [], "processing_error": repr(exc)}
            latency = (time.perf_counter() - t0) * 1000
            failed = True
        rows.append(score_document(doc_id=entry["id"], pred=pred, truth=truth, failed=failed, latency_ms=latency))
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
    by_format: dict[str, list] = defaultdict(list)
    for row, entry in zip(rows, docs, strict=True):
        by_format[entry["format"]].append(row)
    agg = aggregate_scores(rows)
    cls_ok = sum(1 for r in rows if r.classification_ok)
    n = len(rows) or 1
    payload = {
        "cohort": "phase7_sealed",
        "frozen_config": frozen,
        "n_documents": len(rows),
        "aggregate": agg,
        "classification": {"rate": round(cls_ok / n, 4)},
        "by_format": {fmt: aggregate_scores(rs) for fmt, rs in by_format.items()},
        "readiness": {
            "buckets": dict(buckets),
            "automation_coverage_all": round(buckets["correct_auto_ready"] / n, 4),
            "incorrect_automatic_readiness": buckets["incorrect_auto_ready"],
            "operationally_eligible_invoices": op_eligible,
            "automation_coverage_eligible": round(op_auto / op_eligible, 4) if op_eligible else None,
        },
        "critical_field_f1": agg.get("critical_field_f1"),
        "line_item_f1": agg.get("line_cell_f1"),
        "latency_ms_mean": agg.get("mean_latency_ms"),
        "note": "Independent sealed cohort; diagnostic-only comparison to phase5d.",
    }
    OUT.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(json.dumps(payload, indent=2))


if __name__ == "__main__":
    main()