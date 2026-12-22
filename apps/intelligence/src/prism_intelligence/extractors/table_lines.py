"""Layout-oriented line-item extraction from PDF tables and tabular text."""

from __future__ import annotations

import re
from pathlib import Path

import pdfplumber

from prism_intelligence.representation import ConfidenceBasis, LineItem, SourceRef

_SKU_RE = re.compile(r"^(?:SKU|D[57]|C5|P5B|P8)[\w\-./]+$", re.I)
_MONEY = re.compile(r"^\$?([0-9,]+\.?[0-9]*)$")

_TAB_ROW = re.compile(
    r"^(?P<sku>[A-Z]{1,3}[\w\-./]{2,})\t+(?P<qty>[0-9]+(?:\.[0-9]+)?)\t+\$?(?P<unit>[0-9,]+\.?[0-9]*)\t+\$?(?P<total>[0-9,]+\.?[0-9]*)(?:\t+(?P<desc>.*))?$",
    re.I,
)

_GRID_HEADER_HINTS = ("sku", "qty", "unit", "amount", "description", "price")


def _parse_float(raw: str) -> float:
    return float(raw.replace(",", ""))


def _row_from_cells(cells: list[str | None], *, provider: str, excerpt: str) -> LineItem | None:
    cleaned = [(c or "").strip() for c in cells]
    if not any(cleaned):
        return None
    sku_idx = next((i for i, c in enumerate(cleaned) if _SKU_RE.match(c.replace(" ", ""))), None)
    if sku_idx is None:
        return None
    sku = cleaned[sku_idx].replace(" ", "")
    nums: list[tuple[int, float]] = []
    for i, c in enumerate(cleaned):
        m = _MONEY.match(c)
        if m:
            nums.append((i, _parse_float(m.group(1))))
    if len(nums) < 2:
        return None
    nums.sort(key=lambda x: x[0])
    qty = None
    for i, c in enumerate(cleaned):
        if i == sku_idx:
            continue
        if re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", c):
            qty = float(c)
            break
    unit = nums[0][1] if nums else None
    line_total = nums[-1][1] if nums else None
    desc_parts = [c for j, c in enumerate(cleaned) if j != sku_idx and not _MONEY.match(c) and c != str(qty)]
    desc = " ".join(desc_parts)[:120] if desc_parts else None
    return LineItem(
        sku=sku,
        description=desc,
        quantity=qty,
        unit_price=unit,
        line_total=line_total,
        confidence=0.87,
        confidence_basis=ConfidenceBasis.TABLE_PARSE,
        source=SourceRef(provider=provider, text_excerpt=excerpt[:120]),
    )


def extract_line_items_from_pdf_tables(path: Path) -> list[LineItem]:
    items: list[LineItem] = []
    seen: set[str] = set()
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            tables = page.extract_tables() or []
            for table in tables:
                if not table or len(table) < 2:
                    continue
                header = [str(c or "").lower() for c in table[0]]
                if not any(any(h in cell for h in _GRID_HEADER_HINTS) for cell in header):
                    continue
                for row in table[1:]:
                    ex = " | ".join(str(c or "") for c in row)
                    li = _row_from_cells(row, provider="pdfplumber_table", excerpt=ex)
                    if li and li.sku and li.sku not in seen:
                        seen.add(li.sku)
                        items.append(li)
    return items


def extract_tabular_text_lines(text: str, *, provider: str) -> list[LineItem]:
    items: list[LineItem] = []
    seen: set[str] = set()
    for line in text.splitlines():
        m = _TAB_ROW.match(line.strip())
        if not m:
            continue
        sku = m.group("sku")
        if sku in seen:
            continue
        seen.add(sku)
        items.append(
            LineItem(
                sku=sku,
                description=(m.group("desc") or "").strip()[:120] or None,
                quantity=float(m.group("qty")),
                unit_price=_parse_float(m.group("unit")),
                line_total=_parse_float(m.group("total")),
                confidence=0.86,
                confidence_basis=ConfidenceBasis.TABLE_PARSE,
                source=SourceRef(provider=provider, text_excerpt=line.strip()[:120]),
            )
        )
    return items


def merge_line_items(primary: list[LineItem], secondary: list[LineItem]) -> list[LineItem]:
    by_sku: dict[str, LineItem] = {}
    for row in primary + secondary:
        key = (row.sku or "").upper()
        if not key:
            continue
        prev = by_sku.get(key)
        if prev is None or row.confidence > prev.confidence:
            by_sku[key] = row
    return list(by_sku.values())