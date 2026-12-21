"""Phase 5D sealed extraction evaluation — PRISM_EVAL_PHASE5D=1, benchmarks/phase5d_final/."""

from __future__ import annotations

import json
import os
import time
from collections import defaultdict
from pathlib import Path

from prism_intelligence.evaluation import aggregate_scores, score_document
from prism_intelligence.matching.evaluation import wilson_ci
from prism_intelligence.pipeline import run_hybrid_extraction

ROOT = Path(__file__).resolve().parents[1]
FROZEN = ROOT / "experiments" / "phase5d_frozen_config.json"
OUT = ROOT / "experiments" / "output" / "phase5d_sealed_evaluation.json"
MANIFEST = ROOT / "benchmarks" / "phase5d_final" / "manifest.json"
SUITE = ROOT / "benchmarks" / "phase5d_final"


def main() -> None:
    if os.environ.get("PRISM_EVAL_PHASE5D") != "1":
        raise SystemExit("Set PRISM_EVAL_PHASE5D=1 to run independent Phase 5D sealed cohort.")
    frozen = json.loads(FROZEN.read_text(encoding="utf-8"))
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    docs = manifest["documents"]
    rows = []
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
    by_format: dict[str, list] = defaultdict(list)
    for row, entry in zip(rows, docs, strict=True):
        by_format[entry["format"]].append(row)
    cls_ok = sum(1 for r in rows if r.classification_ok)
    agg = aggregate_scores(rows)
    crit_hits = sum(r.critical.tp for r in rows)
    crit_total = crit_hits + sum(r.critical.fp for r in rows)
    payload = {
        "cohort": "phase5d_final",
        "prior_cohorts": {
            "phase5c_sealed": "experiments/output/phase5c_sealed_evaluation.json",
            "phase5b_sealed": "diagnostic_only",
        },
        "frozen_config": frozen,
        "n_documents": len(rows),
        "aggregate": agg,
        "classification": {
            "rate": round(cls_ok / len(rows), 4),
            "n": len(rows),
            "wilson_95ci": wilson_ci(cls_ok, len(rows)),
        },
        "by_format": {k: aggregate_scores(v) for k, v in by_format.items()},
        "critical_f1_wilson_ci": wilson_ci(crit_hits, crit_total),
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(json.dumps(payload, indent=2))


if __name__ == "__main__":
    main()