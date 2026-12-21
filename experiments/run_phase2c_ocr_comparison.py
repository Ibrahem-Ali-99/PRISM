"""Compare OCR strategies on identical development scan cohort."""

from __future__ import annotations

import json
import time
from pathlib import Path

from prism_intelligence.evaluation import aggregate_scores, score_document
from prism_intelligence.extractors import ocr_tesseract_provider
from prism_intelligence.extractors.deterministic import extract_fields_from_text, extract_line_items
from prism_intelligence.extractors.ocr_text_normalize import normalize_ocr_plaintext
from prism_intelligence.classifier import classify_document
from prism_intelligence.pipeline import run_hybrid_extraction, run_provider

ROOT = Path(__file__).resolve().parents[1]
SUITE = ROOT / "benchmarks" / "suite"
MANIFEST = SUITE / "manifest.json"
OUTPUT = Path(__file__).resolve().parent / "output" / "phase2c_ocr_comparison.json"
SCAN_SAMPLE = 20


def _scan_cohort(manifest: dict) -> list[dict]:
    dev = [d for d in manifest["documents"] if d["split"] == "development"]
    scans = [d for d in dev if d["format"] == "synthetic_scan_png"]
    return scans[:SCAN_SAMPLE]


def _score_predict(pred: dict, entry: dict, *, latency: float, failed: bool) -> object:
    return score_document(
        doc_id=entry["id"],
        pred=pred,
        truth=entry["ground_truth"],
        failed=failed,
        latency_ms=latency,
    )


def main() -> None:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    cohort = _scan_cohort(manifest)
    strategies: dict[str, list] = {}

    # Ollama-only
    rows = []
    for entry in cohort:
        path = SUITE / entry["path"]
        t0 = time.perf_counter()
        try:
            rep = run_provider(path, "ollama")
            pred = rep.to_review_payload(extraction_version=1)
            failed = False
            latency = rep.processing.latency_ms
        except Exception as exc:  # noqa: BLE001
            pred = {"fields": {}, "line_items": [], "error": repr(exc)}
            failed = True
            latency = (time.perf_counter() - t0) * 1000
        rows.append(_score_predict(pred, entry, latency=latency, failed=failed))
    strategies["ollama_only"] = aggregate_scores(rows)

    # Tesseract structured + deterministic
    rows = []
    preprocess_steps: dict[str, int] = {}
    for entry in cohort:
        path = SUITE / entry["path"]
        t0 = time.perf_counter()
        failed = False
        try:
            text, fields, lines, _tok, ms, steps = ocr_tesseract_provider.ocr_image_structured(path)
            for s in steps:
                preprocess_steps[s] = preprocess_steps.get(s, 0) + 1
            doc_type, _ = classify_document(text)
            pred = {
                "fields": {
                    k: {
                        "value": v.normalized or v.raw or "",
                        "raw": v.raw,
                        "normalized": v.normalized,
                    }
                    for k, v in fields.items()
                },
                "line_items": [
                    {
                        "sku": li.sku,
                        "qty": li.quantity,
                        "unit_price": li.unit_price,
                        "line_total": li.line_total,
                    }
                    for li in lines
                ],
                "document_type": doc_type.value,
            }
            latency = ms or (time.perf_counter() - t0) * 1000
        except Exception as exc:  # noqa: BLE001
            pred = {"fields": {}, "line_items": [], "error": repr(exc)}
            failed = True
            latency = (time.perf_counter() - t0) * 1000
        rows.append(_score_predict(pred, entry, latency=latency, failed=failed))
    strategies["tesseract_deterministic"] = aggregate_scores(rows)

    # Tesseract plain string (no preprocess module)
    rows = []
    for entry in cohort:
        path = SUITE / entry["path"]
        t0 = time.perf_counter()
        failed = False
        try:
            text, ms = ocr_tesseract_provider.ocr_image_to_text(path)
            text = normalize_ocr_plaintext(text)
            fields = extract_fields_from_text(text, provider="tesseract_plain")
            lines = extract_line_items(text, provider="tesseract_plain")
            pred = {
                "fields": {k: {"value": v.normalized or v.raw or "", "raw": v.raw, "normalized": v.normalized} for k, v in fields.items()},
                "line_items": [{"sku": li.sku, "qty": li.quantity, "unit_price": li.unit_price, "line_total": li.line_total} for li in lines],
                "document_type": "invoice",
            }
            latency = ms
        except Exception as exc:  # noqa: BLE001
            pred = {"fields": {}, "line_items": []}
            failed = True
            latency = (time.perf_counter() - t0) * 1000
        rows.append(_score_predict(pred, entry, latency=latency, failed=failed))
    strategies["tesseract_plain"] = aggregate_scores(rows)

    # Hybrid production path
    rows = []
    for entry in cohort:
        path = SUITE / entry["path"]
        t0 = time.perf_counter()
        try:
            rep = run_hybrid_extraction(path)
            pred = rep.to_review_payload(extraction_version=1)
            failed = False
            latency = rep.processing.latency_ms
        except Exception as exc:  # noqa: BLE001
            pred = {"fields": {}, "line_items": []}
            failed = True
            latency = (time.perf_counter() - t0) * 1000
        rows.append(_score_predict(pred, entry, latency=latency, failed=failed))
    strategies["hybrid_ocr_targeted_mm"] = aggregate_scores(rows)

    paddle_note = "not_installed"
    try:
        from prism_intelligence.extractors import paddleocr_provider

        if paddleocr_provider.paddle_available():
            paddle_note = "available_not_benchmarked_cpu_install_heavy"
    except Exception:
        pass

    before_path = Path(__file__).resolve().parent / "output" / "phase2b_benchmark.json"
    before_scans = None
    if before_path.exists():
        before = json.loads(before_path.read_text(encoding="utf-8"))
        scans = before.get("after_phase2b_corrected_metrics", {}).get("hybrid", {}).get("breakdown", {}).get("by_format", {})
        before_scans = scans.get("synthetic_scan_png")

    out = {
        "cohort": "development_scans_sample",
        "documents": len(cohort),
        "strategies": strategies,
        "preprocess_step_counts": preprocess_steps,
        "paddleocr": paddle_note,
        "before_phase2b_hybrid_scans": before_scans,
        "selected_provider": "tesseract",
        "held_out_touched": False,
    }
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(json.dumps({k: strategies[k] for k in strategies}, indent=2))


if __name__ == "__main__":
    main()