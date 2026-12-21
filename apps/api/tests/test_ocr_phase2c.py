"""Phase 2C OCR path smoke tests (requires Tesseract binary on PATH)."""

from __future__ import annotations

from pathlib import Path

import pytest

from prism_intelligence.extractors.ocr_tesseract_provider import ocr_image_structured, tesseract_available
from prism_intelligence.extractors.ocr_text_normalize import normalize_ocr_plaintext

ROOT = Path(__file__).resolve().parents[3]
SAMPLE = ROOT / "benchmarks" / "suite" / "development" / "family_00" / "invoice_00_03.png"


@pytest.mark.skipif(not tesseract_available(), reason="tesseract_not_installed")
def test_tesseract_structured_ocr_on_sample_scan() -> None:
    text, fields, lines, tokens, latency_ms, steps = ocr_image_structured(SAMPLE)
    assert latency_ms > 0
    assert steps
    assert len(text.strip()) > 80
    assert fields.get("invoice_number") and fields["invoice_number"].raw
    assert len(lines) >= 3
    assert tokens and tokens[0].confidence > 0
    total = fields.get("total")
    assert total and total.source and total.source.bbox


def test_normalize_ocr_qty_glitch() -> None:
    raw = "3. SKU-023 Qty§ Unit $7.10 Total $35.60"
    out = normalize_ocr_plaintext(raw)
    assert "SKU-02-3" in out
    assert "Qty 5" in out