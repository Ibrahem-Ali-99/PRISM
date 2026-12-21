"""Phase 2A development benchmark — compare extraction strategies on dev split."""

from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path

import psutil
from prism_intelligence.pipeline import run_hybrid_extraction, run_provider

ROOT = Path(__file__).resolve().parents[1]
SUITE = ROOT / "benchmarks" / "suite"
MANIFEST = SUITE / "manifest.json"
OUTPUT = Path(__file__).resolve().parent / "output" / "phase2a_benchmark.json"

FIELD_KEYS = ["vendor", "invoice_number", "document_number", "po_reference", "total"]


def _field_match(pred: dict, truth: dict, key: str) -> bool:
    fields = pred.get("fields") or {}
    fv = fields.get(key) or {}
    val = (fv.get("normalized") or fv.get("value") or "").strip().lower()
    if key == "invoice_number" and not val:
        fv = fields.get("document_number") or {}
        val = (fv.get("normalized") or fv.get("value") or "").strip().lower()
    truth_val = str(truth.get(key) or truth.get("document_number") or "").strip().lower()
    if not truth_val:
        return True
    return truth_val in val or val in truth_val


def _score_doc(pred: dict, truth: dict) -> dict:
    hits = {k: _field_match(pred, truth, k) for k in FIELD_KEYS}
    tp = sum(1 for v in hits.values() if v)
    supported = [k for k in FIELD_KEYS if truth.get(k) or (k == "invoice_number" and truth.get("document_number"))]
    precision = tp / max(len(FIELD_KEYS), 1)
    recall = tp / max(len(supported), 1)
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0
    cls_ok = (pred.get("document_type") == truth.get("document_type")) if truth.get("document_type") else False
    line_pred = len(pred.get("line_items") or [])
    line_truth = len(truth.get("line_items") or [])
    line_acc = min(line_pred, line_truth) / max(line_truth, 1)
    return {
        "field_hits": hits,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "classification_ok": cls_ok,
        "line_item_accuracy": round(line_acc, 4),
    }


def _aggregate(rows: list[dict]) -> dict:
    if not rows:
        return {}
    return {
        "documents": len(rows),
        "mean_f1": round(sum(r["f1"] for r in rows) / len(rows), 4),
        "mean_recall": round(sum(r["recall"] for r in rows) / len(rows), 4),
        "mean_precision": round(sum(r["precision"] for r in rows) / len(rows), 4),
        "classification_accuracy": round(sum(1 for r in rows if r["classification_ok"]) / len(rows), 4),
        "mean_line_item_accuracy": round(sum(r["line_item_accuracy"] for r in rows) / len(rows), 4),
        "mean_latency_ms": round(sum(r["latency_ms"] for r in rows) / len(rows), 2),
        "failures": sum(1 for r in rows if r.get("failed")),
    }


def _run_strategy(name: str, docs: list[dict]) -> dict:
    stats: list[dict] = []
    for entry in docs:
        path = SUITE / entry["path"]
        truth = entry["ground_truth"]
        started = time.perf_counter()
        failed = False
        try:
            if name == "hybrid":
                rep = run_hybrid_extraction(path)
                pred = rep.to_review_payload(extraction_version=1)
                latency = rep.processing.latency_ms
            else:
                rep = run_provider(path, name)
                pred = rep.to_review_payload(extraction_version=1)
                latency = rep.processing.latency_ms
        except Exception as exc:  # noqa: BLE001
            pred = {"fields": {}, "line_items": [], "processing_error": repr(exc)}
            latency = (time.perf_counter() - started) * 1000
            failed = True
        row = _score_doc(pred, truth)
        row["latency_ms"] = latency
        row["failed"] = failed
        stats.append(row)
    return _aggregate(stats)


def main() -> None:
    if not MANIFEST.exists():
        subprocess.run(["py", "-3.13", str(ROOT / "benchmarks" / "generate_synthetic_suite.py")], check=True)
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    dev_docs = [d for d in manifest["documents"] if d["split"] == "development"]
    sample = dev_docs[:: max(1, len(dev_docs) // 45)][:45]

    rss_start = psutil.Process().memory_info().rss
    started = time.perf_counter()
    results = {
        "split": "development",
        "sample_size": len(sample),
        "held_out_touched": False,
        "strategies": {
            "deterministic_pdfplumber": _run_strategy("pdfplumber", sample),
            "ocr_docling": _run_strategy("docling", sample),
            "multimodal_ollama": _run_strategy("ollama", sample),
            "hybrid": _run_strategy("hybrid", sample),
        },
        "wall_ms": round((time.perf_counter() - started) * 1000, 2),
        "rss_delta_mb": round((psutil.Process().memory_info().rss - rss_start) / (1024 * 1024), 2),
    }
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"Wrote {OUTPUT}")


if __name__ == "__main__":
    main()