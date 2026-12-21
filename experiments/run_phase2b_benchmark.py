"""Phase 2B benchmark — corrected metrics, ablations, dev cohort only."""

from __future__ import annotations

import json
import time
from collections import defaultdict
from pathlib import Path

import psutil
from prism_intelligence.evaluation import DocumentScore, aggregate_scores, score_document
from prism_intelligence.pipeline import run_hybrid_extraction, run_provider

ROOT = Path(__file__).resolve().parents[1]
SUITE = ROOT / "benchmarks" / "suite"
MANIFEST = SUITE / "manifest.json"
OUTPUT = Path(__file__).resolve().parent / "output" / "phase2b_benchmark.json"
PHASE2A = Path(__file__).resolve().parent / "output" / "phase2a_benchmark.json"


def _run(strategy: str, cohort: list[dict]) -> tuple[dict, list[DocumentScore]]:
    rows: list[DocumentScore] = []
    for entry in cohort:
        path = SUITE / entry["path"]
        truth = entry["ground_truth"]
        failed = False
        t0 = time.perf_counter()
        try:
            if strategy == "hybrid":
                rep = run_hybrid_extraction(path)
            else:
                rep = run_provider(path, strategy)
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


def _breakdown(rows: list[DocumentScore], cohort: list[dict]) -> dict:
    by_type: dict[str, list[DocumentScore]] = defaultdict(list)
    by_format: dict[str, list[DocumentScore]] = defaultdict(list)
    for row, entry in zip(rows, cohort, strict=True):
        by_type[entry["ground_truth"]["document_type"]].append(row)
        by_format[entry["format"]].append(row)
    return {
        "by_document_type": {k: aggregate_scores(v) for k, v in by_type.items()},
        "by_format": {k: aggregate_scores(v) for k, v in by_format.items()},
    }


def main() -> None:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    dev = [d for d in manifest["documents"] if d["split"] == "development"]

    rss0 = psutil.Process().memory_info().rss
    started = time.perf_counter()
    strategies = {}
    detail_rows: dict[str, list[DocumentScore]] = {}
    for name, provider in [
        ("pdfplumber", "pdfplumber"),
        ("ocr_router", "docling"),
        ("ollama_structured", "ollama"),
        ("hybrid", "hybrid"),
    ]:
        agg, rows = _run(provider, dev)
        strategies[name] = agg
        strategies[name]["breakdown"] = _breakdown(rows, dev)
        detail_rows[name] = rows

    ablations = {
        "hybrid_vs_pdfplumber_critical_f1_delta": round(
            strategies["hybrid"]["critical_field_f1"] - strategies["pdfplumber"]["critical_field_f1"],
            4,
        ),
        "hybrid_failure_rate": strategies["hybrid"]["failure_rate"],
        "pdfplumber_failure_rate": strategies["pdfplumber"]["failure_rate"],
    }

    before = json.loads(PHASE2A.read_text(encoding="utf-8")) if PHASE2A.exists() else None
    out = {
        "cohort": "development",
        "documents": len(dev),
        "held_out_touched": False,
        "before_phase2a_legacy_metrics": before,
        "after_phase2b_corrected_metrics": strategies,
        "ablations": ablations,
        "routing_failure_notes": "See processing.routing_log per document in sample exports",
        "wall_ms": round((time.perf_counter() - started) * 1000, 2),
        "rss_delta_mb": round((psutil.Process().memory_info().rss - rss0) / (1024 * 1024), 2),
    }
    OUTPUT.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(json.dumps({k: strategies[k] for k in strategies}, indent=2))
    print(f"Wrote {OUTPUT}")


if __name__ == "__main__":
    main()