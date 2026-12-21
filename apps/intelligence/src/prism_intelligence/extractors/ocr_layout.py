"""Layout-aware parsing from OCR tokens (text + bounding boxes)."""

from __future__ import annotations

import re
from dataclasses import dataclass

from prism_intelligence.extractors.deterministic import extract_fields_from_text, extract_line_items
from prism_intelligence.extractors.ocr_text_normalize import normalize_ocr_plaintext
from prism_intelligence.representation import BoundingBox, ConfidenceBasis, FieldValue, LineItem, SourceRef

@dataclass
class OcrToken:
    text: str
    page: int
    x0: float
    y0: float
    x1: float
    y1: float
    confidence: float
    line_id: int = 0


def tokens_to_reading_order_text(tokens: list[OcrToken]) -> str:
    if not tokens:
        return ""
    by_line: dict[int, list[OcrToken]] = {}
    for tok in tokens:
        by_line.setdefault(tok.line_id, []).append(tok)
    lines: list[str] = []
    for lid in sorted(by_line):
        row = sorted(by_line[lid], key=lambda t: t.x0)
        lines.append(" ".join(t.text for t in row if t.text.strip()))
    return normalize_ocr_plaintext("\n".join(lines))


def _assign_line_ids(tokens: list[OcrToken]) -> list[OcrToken]:
    if not tokens:
        return tokens
    heights = sorted(t.y1 - t.y0 for t in tokens)
    median_h = heights[len(heights) // 2] if heights else 14.0
    y_tol = max(8.0, median_h * 0.55)
    sorted_t = sorted(tokens, key=lambda t: (t.y0 + t.y1) / 2)
    clusters: list[list[OcrToken]] = []
    for tok in sorted_t:
        cy = (tok.y0 + tok.y1) / 2
        if not clusters:
            clusters.append([tok])
            continue
        last_cy = sum((t.y0 + t.y1) / 2 for t in clusters[-1]) / len(clusters[-1])
        if abs(cy - last_cy) <= y_tol:
            clusters[-1].append(tok)
        else:
            clusters.append([tok])
    out: list[OcrToken] = []
    for lid, cluster in enumerate(clusters):
        for tok in cluster:
            tok.line_id = lid
            out.append(tok)
    return out


def parse_tokens(tokens: list[OcrToken], *, provider: str) -> tuple[str, dict[str, FieldValue], list[LineItem]]:
    tokens = _assign_line_ids(tokens)
    text = tokens_to_reading_order_text(tokens)
    fields = extract_fields_from_text(text, provider=provider)
    lines = extract_line_items(text, provider=provider)
    if len(lines) < 2:
        layout_lines = extract_line_items_layout(tokens, provider=provider)
        if len(layout_lines) > len(lines):
            lines = layout_lines
    fields = _attach_field_bboxes(fields, tokens, provider)
    lines = _attach_line_bboxes(lines, tokens, provider)
    return text, fields, lines


_QTY_TOKEN = re.compile(r"^(?:qty|oty|gly|qly|oty\?)$", re.I)
_NUM = re.compile(r"^[0-9]+(?:\.[0-9]{1,2})?$")
_MONEY = re.compile(r"^\$?([0-9]+(?:\.[0-9]{1,2})?)$")
_SKU = re.compile(r"^SKU[-–][0-9]{2}[-–][0-9]$", re.I)


def extract_line_items_layout(tokens: list[OcrToken], *, provider: str) -> list[LineItem]:
    tokens = _assign_line_ids(tokens)
    by_line: dict[int, list[OcrToken]] = {}
    for tok in tokens:
        by_line.setdefault(tok.line_id, []).append(tok)
    items: list[LineItem] = []
    for lid in sorted(by_line):
        row = sorted(by_line[lid], key=lambda t: t.x0)
        words = [t.text.strip() for t in row if t.text.strip()]
        if not words:
            continue
        joined = " ".join(words)
        if not _SKU.search(joined.replace(" ", "")) and "SKU" not in joined.upper():
            continue
        sku = None
        qty = unit = total = None
        for i, w in enumerate(words):
            clean = w.rstrip(",.")
            if sku is None and re.match(r"SKU", clean, re.I):
                sku = clean.replace("—", "-").replace("–", "-")
                if i + 1 < len(words) and _SKU.match(words[i + 1].replace(" ", "")):
                    sku = words[i + 1].replace("—", "-")
            if _QTY_TOKEN.match(clean) and i + 1 < len(words):
                nxt = words[i + 1].replace(",", "")
                if _NUM.match(nxt):
                    qty = float(nxt)
            if clean.lower() == "unit" and i + 1 < len(words):
                m = _MONEY.match(words[i + 1].replace(",", ""))
                if m:
                    unit = float(m.group(1))
            if clean.lower() == "total" and i + 1 < len(words):
                m = _MONEY.match(words[i + 1].replace(",", ""))
                if m:
                    total = float(m.group(1))
        if sku and qty is not None and unit is not None and total is not None:
            bbox_tokens = [t for t in row if t.text.strip()]
            src = _bbox_source(bbox_tokens, provider, joined[:100])
            items.append(
                LineItem(
                    sku=sku,
                    quantity=qty,
                    unit_price=unit,
                    line_total=total,
                    confidence=0.82,
                    confidence_basis=ConfidenceBasis.OCR_LAYOUT,
                    source=src,
                )
            )
    return items


def _bbox_source(tokens: list[OcrToken], provider: str, excerpt: str) -> SourceRef | None:
    if not tokens:
        return SourceRef(provider=provider, text_excerpt=excerpt[:120])
    x0 = min(t.x0 for t in tokens)
    y0 = min(t.y0 for t in tokens)
    x1 = max(t.x1 for t in tokens)
    y1 = max(t.y1 for t in tokens)
    return SourceRef(
        page=tokens[0].page,
        bbox=BoundingBox(page=tokens[0].page, x0=x0, y0=y0, x1=x1, y1=y1),
        text_excerpt=excerpt[:120],
        provider=provider,
    )


def _attach_field_bboxes(fields: dict[str, FieldValue], tokens: list[OcrToken], provider: str) -> dict[str, FieldValue]:
    for key, fv in fields.items():
        if not fv.raw or fv.source and fv.source.bbox:
            continue
        needle = (fv.normalized or fv.raw).lower()
        if len(needle) < 2:
            continue
        hits = [t for t in tokens if needle in t.text.lower() or t.text.lower() in needle]
        if not hits:
            for t in tokens:
                if any(part in t.text.lower() for part in needle.split() if len(part) > 3):
                    hits.append(t)
        if hits:
            fv.source = _bbox_source(hits, provider, fv.raw or "")
            fv.confidence_basis = ConfidenceBasis.OCR_LAYOUT
    return fields


def _attach_line_bboxes(lines: list[LineItem], tokens: list[OcrToken], provider: str) -> list[LineItem]:
    for item in lines:
        if item.source and item.source.bbox:
            continue
        if not item.sku:
            continue
        sku_key = item.sku.split("-")[0] if item.sku else ""
        hits = [t for t in tokens if item.sku.lower() in t.text.lower() or (sku_key and sku_key in t.text)]
        if hits:
            row_ids = {t.line_id for t in hits}
            row_toks = [t for t in tokens if t.line_id in row_ids]
            item.source = _bbox_source(row_toks or hits, provider, item.sku)
    return lines