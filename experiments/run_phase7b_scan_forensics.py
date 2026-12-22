"""Compare PDF text path vs rasterized PNG OCR for diagnostic scan failure analysis."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from prism_intelligence.evaluation import score_document
from prism_intelligence.extractors.ocr_router import extract_text_with_ocr
from prism_intelligence.extractors.ocr_tesseract_provider import ocr_image_to_text
from prism_intelligence.pipeline import run_hybrid_extraction
from prism_intelligence.extractors.pdfplumber_provider import extract_with_pdfplumber

SUITE = ROOT / "benchmarks" / "suite"
MANIFEST = json.loads((SUITE / "manifest.json").read_text(encoding="utf-8"))
OUT = ROOT / "experiments" / "output" / "phase7b_scan_forensics.json"

# Development pairs: same family has .pdf and synthetic scan png for several invoices.
PAIRS = [
    ("development/family_00/invoice_00_00.pdf", "development/family_00/invoice_00_03.png"),
    ("development/family_01/invoice_01_00.pdf", "development/family_01/invoice_01_03.png"),
    ("held_out/family_03/invoice_03_06.pdf", "held_out/family_00/invoice_00_09.png"),
]


def _analyze(path: Path, truth: dict, label: str) -> dict:
    rep = run_hybrid_extraction(path)
    pred = rep.to_review_payload(extraction_version=1)
    score = score_document(doc_id=path.name, pred=pred, truth=truth, failed=False, latency_ms=rep.processing.latency_ms)
    raw_ocr = ""
    if path.suffix.lower() == ".png":
        try:
            raw_ocr, _ms = ocr_image_to_text(path)
        except Exception as exc:  # noqa: BLE001
            raw_ocr = f"error:{exc!r}"
    text_pdf = ""
    if path.suffix.lower() == ".pdf":
        text_pdf, _, _, _, _ = extract_with_pdfplumber(path)
    return {
        "label": label,
        "path": str(path.relative_to(SUITE)),
        "providers": rep.processing.providers_used,
        "ocr_chars": len(raw_ocr) if raw_ocr else len(text_pdf),
        "critical_f1": score.critical.f1,
        "critical_tp_fp_fn": (score.critical.tp, score.critical.fp, score.critical.fn),
        "line_f1": score.line_cell.f1,
        "validation_errors": list(rep.validation_errors or []),
        "pred_vendor": (pred.get("fields") or {}).get("vendor", {}).get("value"),
        "pred_total": (pred.get("fields") or {}).get("total", {}).get("value"),
        "truth_total": truth.get("total"),
        "ocr_excerpt": (raw_ocr or text_pdf)[:400],
    }


def main() -> None:
    by_path = {d["path"]: d for d in MANIFEST["documents"]}
    rows = []
    for pdf_rel, png_rel in PAIRS:
        if pdf_rel not in by_path or png_rel not in by_path:
            continue
        truth_pdf = by_path[pdf_rel]["ground_truth"]
        truth_png = by_path[png_rel]["ground_truth"]
        rows.append(_analyze(SUITE / pdf_rel, truth_pdf, "digital_pdf"))
        rows.append(_analyze(SUITE / png_rel, truth_png, "scan_png"))
        rows.append(
            {
                "pair_note": pdf_rel,
                "same_family_truth": truth_pdf.get("vendor") == truth_png.get("vendor"),
            }
        )

    # Sealed scan sample
    sealed_scans = [d for d in MANIFEST["documents"] if d["split"] == "held_out" and d["format"] == "synthetic_scan_png" and d["ground_truth"].get("document_type") == "invoice"][:5]
    for entry in sealed_scans:
        rows.append(_analyze(SUITE / entry["path"], entry["ground_truth"], "held_out_sealed_scan"))

    payload = {"samples": rows, "note": "Pair 3 mismatched paths intentionally shows held_out layout drift."}
    OUT.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(json.dumps(payload, indent=2)[:4000])


if __name__ == "__main__":
    main()