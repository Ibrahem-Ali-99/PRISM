from __future__ import annotations

import os
import time
from pathlib import Path

import pdfplumber

from prism_intelligence.extractors.deterministic import extract_fields_from_text, extract_line_items
from prism_intelligence.extractors.pdfplumber_text_normalize import normalize_pdfplumber_text
from prism_intelligence.extractors.table_lines import (
    extract_line_items_from_pdf_tables,
    extract_tabular_text_lines,
    merge_line_items,
)
from prism_intelligence.representation import FieldValue


def profile_pdf(path: Path) -> dict:
    with pdfplumber.open(path) as pdf:
        pages_text: list[str] = []
        char_total = 0
        for page in pdf.pages:
            text = page.extract_text() or ""
            pages_text.append(text)
            char_total += len(text.strip())
        page_count = len(pdf.pages)
    avg_chars = char_total / max(page_count, 1)
    return {
        "page_count": page_count,
        "char_total": char_total,
        "avg_chars_per_page": avg_chars,
        "has_usable_text": avg_chars >= 80,
        "pages_text": pages_text,
    }


def extract_with_pdfplumber(path: Path) -> tuple[str, dict[str, FieldValue], list, float, dict]:
    started = time.perf_counter()
    profile = profile_pdf(path)
    text = "\n".join(profile["pages_text"])
    if os.environ.get("PRISM_PDFPLUMBER_TAB_NORM", "1") != "0":
        text = normalize_pdfplumber_text(text)
    fields = extract_fields_from_text(text, provider="pdfplumber")
    lines = extract_line_items(text, provider="pdfplumber")
    if os.environ.get("PRISM_TABLE_EXTRACT", "1") != "0":
        table_lines = extract_line_items_from_pdf_tables(path)
        tab_lines = extract_tabular_text_lines(text, provider="pdfplumber")
        lines = merge_line_items(lines, merge_line_items(table_lines, tab_lines))
    latency = (time.perf_counter() - started) * 1000
    return text, fields, lines, latency, profile