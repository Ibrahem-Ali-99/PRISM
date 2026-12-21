"""Phase 5 extraction optimization — development + calibration only (not held-out)."""

from __future__ import annotations

import json
import time
from pathlib import Path

from prism_intelligence.evaluation import DocumentScore, aggregate_scores, score_document
from prism_intelligence.pipeline import run_hybrid_extraction

ROOT = Path(__file__).resolve().parents[1]
SUITE = ROOT / "benchmarks" / "suite"
MANIFEST = SUITE / "manifest.json"
OUT = ROOT / "experiments" / "output" / "phase5_extraction_dev_compare.json"
BASELINE = ROOT / "experiments" / "output" / "phase2c_benchmark.json"


def _run(cohort: list[dict]) -> tuple[dict, list[DocumentScore]]:
    rows: list[DocumentScore] = []
    for entry in cohort:
        path = SUITE / entry["path"]
        truth = entry["ground_truth"]
        failed = False
        t0 = time.perf_counter()
        try:
            rep = run_hybrid_extraction(path)
            pred = rep.to_review_payload(extraction_version=1)
            latency = rep.processing.latency_ms or (time.perf_counter() - t0) * 1000
        except Exception as exc:  # noqa: BLE001
            pred = {"fields": {}, "line_items": [], "processing_error": repr(exc)}
            latency = (time.perf_counter() - t0) * 1000
            failed = True
        rows.append(
            score_document(
                doc_id=entry["id"],
                pred=pred,
                truth=truth,
                failed=failed,
                latency_ms=latency,
            )
        )
    return aggregate_scores(rows), rows


def main() -> None:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    cohort = [d for d in manifest["documents"] if d["split"] in {"development", "calibration"}]
    digital = [d for d in cohort if d["format"] == "digital_pdf"]
    scanned = [d for d in cohort if d["format"] != "digital_pdf"]
    agg_all, _ = _run(cohort)
    agg_digital, _ = _run(digital)
    agg_scanned, _ = _run(scanned)
    baseline_hybrid = None
    if BASELINE.is_file():
        baseline_hybrid = json.loads(BASELINE.read_text(encoding="utf-8")).get("strategies", {}).get("hybrid")
    payload = {
        "splits": ["development", "calibration"],
        "n_documents": len(cohort),
        "phase5_hybrid": agg_all,
        "digital_pdf_guardrail": agg_digital,
        "scanned_focus": agg_scanned,
        "phase2c_baseline_hybrid_dev_only": baseline_hybrid,
        "delta_critical_f1_vs_phase2c_dev": None,
    }
    if baseline_hybrid and baseline_hybrid.get("critical_field_f1") is not None:
        payload["delta_critical_f1_vs_phase2c_dev"] = round(
            agg_all["critical_field_f1"] - baseline_hybrid["critical_field_f1"], 4
        )
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(json.dumps(payload, indent=2))


if __name__ == "__main__":
    main()