"""Phase 2B: audit prior benchmark methodology and dataset splits."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from prism_intelligence.evaluation import aggregate_scores, score_document
from prism_intelligence.pipeline import run_provider

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "benchmarks" / "suite" / "manifest.json"
OUTPUT = Path(__file__).resolve().parent / "output" / "phase2b_integrity_audit.json"


def _legacy_field_match(pred: dict, truth: dict, key: str) -> bool:
    fields = pred.get("fields") or {}
    fv = fields.get(key) or {}
    val = (fv.get("normalized") or fv.get("value") or "").strip().lower()
    truth_val = str(truth.get(key) or truth.get("document_number") or "").strip().lower()
    if not truth_val:
        return True
    return truth_val in val or val in truth_val


def _legacy_score(pred: dict, truth: dict) -> dict:
    keys = ["vendor", "invoice_number", "document_number", "po_reference", "total"]
    hits = {k: _legacy_field_match(pred, truth, k) for k in keys}
    tp = sum(1 for v in hits.values() if v)
    precision = tp / len(keys)
    recall = tp / max(len(keys), 1)
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0
    return {"f1": f1, "classification_ok": pred.get("document_type") == truth.get("document_type")}


def main() -> None:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    docs = manifest["documents"]
    counts = {
        "total": len(docs),
        "by_split": dict(Counter(d["split"] for d in docs)),
        "by_type": dict(Counter(d["ground_truth"]["document_type"] for d in docs)),
        "by_format": dict(Counter(d["format"] for d in docs)),
        "by_layout": len({d["layout_family"] for d in docs}),
    }
    dev = [d for d in docs if d["split"] == "development"]
    sample = dev[:12]

    ollama_findings: list[dict] = []
    identical_cases: list[dict] = []
    for entry in sample:
        path = ROOT / "benchmarks" / "suite" / entry["path"]
        truth = entry["ground_truth"]
        pdf = run_provider(path, "pdfplumber").to_review_payload(extraction_version=1)
        try:
            ocr = run_provider(path, "docling").to_review_payload(extraction_version=1)
        except Exception as exc:  # noqa: BLE001
            ocr = {"fields": {}, "processing_error": repr(exc)}
        ollama = run_provider(path, "ollama").to_review_payload(extraction_version=1)
        legacy_o = _legacy_score(ollama, truth)
        new_o = score_document(doc_id=entry["id"], pred=ollama, truth=truth, failed=False, latency_ms=0)
        ollama_findings.append(
            {
                "path": entry["path"],
                "legacy_classification_counted": legacy_o["classification_ok"],
                "pred_document_type": ollama.get("document_type"),
                "legacy_line_proxy": len(ollama.get("line_items") or []),
                "corrected_critical_f1": new_o.critical.f1,
                "root_cause_0pct_classification": "Phase 2A ollama benchmark forced DocumentType.AMBIGUOUS; legacy metric ignored extracted types",
            }
        )
        if _legacy_score(pdf, truth)["f1"] == _legacy_score(ocr, truth)["f1"]:
            identical_cases.append(
                {
                    "path": entry["path"],
                    "reason": "legacy scorer awards free TP when GT field empty; both providers same wrong totals",
                }
            )

    report = {
        "dataset_counts": counts,
        "development_documents": len(dev),
        "held_out_touched": False,
        "legacy_evaluation_defects": [
            "Missing GT fields counted as true positives (inflated precision/recall)",
            "Fixed 5-field denominator regardless of document type",
            "Line-item metric used row-count ratio, not cell F1",
            "Failed OCR documents excluded from penalty in some runs (empty pred + free passes)",
            "Ollama strategy never set document_type from model output",
        ],
        "ollama_sample_findings": ollama_findings,
        "identical_f1_explanations": identical_cases,
        "corrected_evaluation_module": "prism_intelligence.evaluation",
    }
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"Wrote {OUTPUT}")


if __name__ == "__main__":
    main()