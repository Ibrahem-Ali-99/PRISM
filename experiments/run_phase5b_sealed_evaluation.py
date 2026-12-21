"""Phase 5B sealed cohort evaluation — requires PRISM_EVAL_SEALED=1."""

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
FROZEN = ROOT / "experiments" / "phase5b_frozen_config.json"
OUT = ROOT / "experiments" / "output" / "phase5b_sealed_evaluation.json"
MANIFEST = ROOT / "benchmarks" / "phase5b_sealed" / "manifest.json"
SUITE = ROOT / "benchmarks" / "phase5b_sealed"


def _wilson_rate(successes: int, trials: int) -> dict:
    if trials <= 0:
        return {"rate": None, "n": trials, "wilson_95ci": None}
    return {"rate": round(successes / trials, 4), "n": trials, "wilson_95ci": wilson_ci(successes, trials)}


def main() -> None:
    if os.environ.get("PRISM_EVAL_SEALED") != "1":
        raise SystemExit("Set PRISM_EVAL_SEALED=1 to run sealed evaluation (frozen implementation gate).")

    frozen = json.loads(FROZEN.read_text(encoding="utf-8")) if FROZEN.is_file() else {}
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    docs = manifest.get("documents") or []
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
        rows.append(
            score_document(doc_id=entry["id"], pred=pred, truth=truth, failed=failed, latency_ms=latency)
        )

    by_format: dict[str, list[DocumentScore]] = defaultdict(list)
    for row, entry in zip(rows, docs, strict=True):
        by_format[entry["format"]].append(row)

    cls_ok = sum(1 for r in rows if r.classification_ok)
    payload = {
        "cohort": "phase5b_sealed",
        "frozen_config": frozen,
        "manifest_verification": {"expected": len(docs), "actual": len(rows), "match": len(docs) == len(rows)},
        "prior_cohort_note": "Phase 5 held-out (n=33) remains historical; do not re-tune on that split.",
        "extraction": {
            "n_documents": len(rows),
            "aggregate": aggregate_scores(rows),
            "classification": _wilson_rate(cls_ok, len(rows)),
            "by_format": {k: aggregate_scores(v) for k, v in by_format.items()},
        },
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(json.dumps(payload, indent=2))


if __name__ == "__main__":
    main()