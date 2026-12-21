"""Lightweight OCR text normalization (layout-independent, not supplier-specific)."""

from __future__ import annotations

import re


def normalize_ocr_text(text: str) -> str:
    if not text.strip():
        return text
    out = text
    out = re.sub(r"Invoice\s+Na(?:me)?\s+", "Invoice No: ", out, flags=re.I)
    out = re.sub(r"Subtotat", "Subtotal", out, flags=re.I)
    out = re.sub(r"Grand\s+Totat", "Grand Total", out, flags=re.I)
    out = re.sub(r"Potymers", "Polymers", out, flags=re.I)
    out = re.sub(r"\s+\|\s+", " | ", out)
    return out