from __future__ import annotations

import time
from pathlib import Path

from prism_intelligence.extractors.deterministic import extract_fields_from_text, extract_line_items
from prism_intelligence.representation import FieldValue


def extract_with_docling(path: Path) -> tuple[str, dict[str, FieldValue], list, float, float | None]:
    """Layout/OCR extraction. May fail on some environments (see Phase 2A PyTorch/Docling notes)."""
    """OCR / layout-aware extraction. Returns (text, fields, lines, latency_ms, init_ms)."""
    init_started = time.perf_counter()
    from docling.document_converter import DocumentConverter

    converter = DocumentConverter()
    init_ms = (time.perf_counter() - init_started) * 1000
    started = time.perf_counter()
    result = converter.convert(str(path))
    text = result.document.export_to_markdown()
    fields = extract_fields_from_text(text, provider="docling")
    for fv in fields.values():
        if fv.raw:
            fv.confidence = min(fv.confidence, 0.85)
            fv.confidence_basis = fv.confidence_basis  # noqa — ocr still deterministic parse
            if fv.source:
                fv.source.provider = "docling"
    lines = extract_line_items(text, provider="docling")
    latency = (time.perf_counter() - started) * 1000
    return text, fields, lines, latency, init_ms