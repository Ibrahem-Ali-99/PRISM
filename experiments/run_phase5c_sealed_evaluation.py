"""Phase 5C sealed extraction evaluation — requires PRISM_EVAL_PHASE5C=1."""

from __future__ import annotations

import json
import os
import time
from collections import defaultdict
from pathlib import Path

from prism_intelligence.evaluation import DocumentScore, aggregate_scores, score_document
from prism_intelligence.matching.evaluation import wilson_ci
from prism_intelligence.pipeline import run_hybrid_extraction

ROOT = Path(__file__).resolve().parents[1]
FROZEN = ROOT / "experiments" / "phase5c_frozen_config.json"
OUT = ROOT / "experiments" / "output" / "phase5c_sealed_evaluation.json"
MANIFEST = ROOT / "benchmarks" / "phase5c_sealed" / "manifest.json"
SUITE = ROOT / "benchmarks" / "phase5c_sealed"


def main() -> None:
    if os.environ.get("PRISM_EVAL_PHASE5C") != "1":
        raise SystemExit("Set PRISM_EVAL_PHASE5C=1 (pipeline frozen in phase5c_frozen_config.json).")
    frozen = json.loads(FROZEN.read_text(encoding="utf-8")) if FROZEN.is_file() else {}
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    docs = manifest["documents"]
    rows: list[DocumentScore] = []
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
    by_format: dict[str, list[DocumentScore]] = defaultdict(list)
    for row, entry in zip(rows, docs, strict=True):
        by_format[entry["format"]].append(row)
    cls_ok = sum(1 for r in rows if r.classification_ok)
    agg = aggregate_scores(rows)
    payload = {
        "cohort": "phase5c_sealed",
        "prior_cohorts": {"phase5_held_out": "historical", "phase5b_sealed": "diagnostic_only"},
        "frozen_config": frozen,
        "n_documents": len(rows),
        "aggregate": agg,
        "classification": {
            "rate": round(cls_ok / len(rows), 4),
            "n": len(rows),
            "wilson_95ci": wilson_ci(cls_ok, len(rows)),
        },
        "by_format": {k: aggregate_scores(v) for k, v in by_format.items()},
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(json.dumps(payload, indent=2))


if __name__ == "__main__":
    main()