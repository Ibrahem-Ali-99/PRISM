"""Normalize pdfplumber text quirks (tab layouts rendered as letter 'n' delimiters)."""

from __future__ import annotations

import re

_TAB_HEADER = re.compile(r"SKUnQtynUnitnAmount", re.I)
_INVOICE_NO_N = re.compile(r"Invoice\s*No\.n", re.I)
_TAB_ROW = re.compile(
    r"^(?P<sku>P8-[\w-]+)n(?P<qty>\d+(?:\.\d+)?)n(?P<unit>\d+(?:\.\d+)?)n(?P<total>\d+(?:\.\d+)?)\s*$",
    re.M | re.I,
)


def normalize_pdfplumber_text(text: str) -> str:
    if not text or "n" not in text:
        return text
    out = _INVOICE_NO_N.sub("Invoice #:\t", text)
    out = _TAB_HEADER.sub("SKU\tQty\tUnit\tAmount", out)
    out = _TAB_ROW.sub(
        lambda m: f"{m.group('sku')}\t{m.group('qty')}\t{m.group('unit')}\t{m.group('total')}",
        out,
    )
    return out