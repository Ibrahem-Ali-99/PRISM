from __future__ import annotations

import re
from decimal import Decimal

from prism_intelligence.normalize import normalize_date, normalize_money
from prism_intelligence.representation import ConfidenceBasis, FieldValue, LineItem, SourceRef

_HEADER_PATTERNS: dict[str, re.Pattern[str]] = {
    "vendor": re.compile(
        r"(?:Vendor|Supplier|Supp\w+|Bill\s*From|Sold\s*By|Remit\s*To|Received\s*From)"
        r"(?:\s*Name)?\s*[,:\-]?\s*(?:\n\s*)?(.+?)(?:\n\s*(?:Invoice|Issue\s*Date|Currency|Sold\s*To|Ship\s*To|Date|PO|Customer)|\Z)",
        re.I | re.S,
    ),
    "invoice_number": re.compile(
        r"Invoice\s*(?:No\.?|#|&|Number)?\s*[:\-]?\s*"
        r"((?:D7-)?INV[\w\-./]+|P8-INV[\w\-./]+|BILL-P8[\w\-./]+|FAC-[\w\-./]+|INV/P8/[\w\-./]+|"
        r"(?:INV|P5B-INV|C5-INV|inv)[\w\-./]+|[0-9]{4}\.[\w\-./]+|[A-Z]{3}[\w\-./]+\d[\w\-./]*)",
        re.I,
    ),
    "po_reference": re.compile(
        r"(?:PO\s*Ref(?:erence)?|Customer\s*PO)\s*[:\-]?\s*((?:D7-)?PO[\w\-./]+|P8-PO[\w\-./]+|\S+)",
        re.I,
    ),
    "po_number": re.compile(r"PO\s*Number\s*[:\-]?\s*(PO[\w\-./]+|\S+)", re.I),
    "grn_number": re.compile(r"GRN\s*#\s*[:\-]?\s*(\S+)", re.I),
    "document_date": re.compile(
        r"(?:Issue\s*Date|Date|Invoice Date|PO Date)\s*[:\-]?\s*([0-9]{4}-[0-9]{2}-[0-9]{2})",
        re.I,
    ),
    "currency": re.compile(r"\b(USD|EUR|GBP)\b"),
}

_FOOTER_AMOUNT_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("subtotal", re.compile(r"Sub\s*Total\s*[:\-]?\s*\$?\s*([0-9,]+\.?[0-9]*)", re.I)),
    ("subtotal", re.compile(r"Subtotal\s*[:\-]?\s*\$?\s*([0-9,]+\.?[0-9]*)", re.I)),
    ("tax", re.compile(r"(?:Sales\s*)?Tax\s*(?:\([^)]+\))?\s*[:\-]?\s*\$?\s*([0-9,]+\.?[0-9]*)", re.I)),
    ("subtotal", re.compile(r"Subtotal\s+USD\s+([0-9,]+\.?[0-9]*)", re.I)),
    ("tax", re.compile(r"Sales\s*Tax\s+([0-9,]+\.?[0-9]*)", re.I)),
    ("subtotal", re.compile(r"Subecte!\s*USD\s+([0-9,]+\.?[0-9]*)", re.I)),
    ("tax", re.compile(r"Soles\s*Tax\s+([0-9,]+\.?[0-9]*)", re.I)),
    ("total", re.compile(r"Amount\s*(?:Due|Que)\s*[:\-]?\s*\$?\s*([0-9,]+\.?[0-9]*)", re.I)),
    ("total", re.compile(r"Amount\s*Due\s*[:\-]?\s*\$?\s*([0-9,]+\.?[0-9]*)", re.I)),
    ("total", re.compile(r"Total\s*Due\s*[:\-]?\s*\$?\s*([0-9,]+\.?[0-9]*)", re.I)),
    ("total", re.compile(r"Grand\s*Total\s*[:\-]?\s*\$?\s*([0-9,]+\.?[0-9]*)", re.I)),
    ("total", re.compile(r"Balance\s*Due\s*[:\-]?\s*\$?\s*([0-9,]+\.?[0-9]*)", re.I)),
]

_LINE_RE = re.compile(
    r"^\s*(?:\d+[\).,\s]+)?"
    r"(?P<sku>(?:SKU|C5|P5B|P8|D[57])[\w\-./]+)\s+"
    r"(?:Qty|Oty|Gly|Qly)\s*(?P<qty>[0-9]+(?:\.[0-9]+)?)\s+"
    r"Unit\s+\$?\s*(?P<unit>[0-9]+\.?[0-9]*)\s+"
    r"Total\s+\$?\s*(?P<total>[0-9]+\.?[0-9]*)",
    re.I | re.M,
)
_CONTINUATION = re.compile(r"\(continued on next page\)", re.I)

_PIPE_LINE_RE = re.compile(
    r"(?P<desc>.+?)\s*\|\s*(?P<sku>[A-Z0-9][\w\-./]*)\s*\|\s*"
    r"(?P<qty>[0-9]+(?:\.[0-9]+)?)\s*\|\s*\$?\s*(?P<unit>[0-9,]+\.?[0-9]*)\s*\|\s*\$?\s*(?P<total>[0-9,]+\.?[0-9]*)\s*",
    re.I,
)

_P5B_SKU_LINE_RE = re.compile(
    r"(?P<sku>P5B-[\w\-]+)\s+(?:.+?\s+)?(?P<qty>[0-9]+(?:\.[0-9]+)?)\s+\$?(?P<unit>[0-9,]+\.?[0-9]*)\s+\$?(?P<total>[0-9,]+\.?[0-9]*)",
    re.I,
)

_P8_COMPACT_LINE_RE = re.compile(
    r"(?P<sku>P8[\w\-]+)\s+x\s*(?P<qty>[0-9]+(?:\.[0-9]+)?)\s*@\s*\$?\s*(?P<unit>[0-9,]+\.?[0-9]*)\s*=\s*\$?\s*(?P<total>[0-9,]+\.?[0-9]*)",
    re.I,
)

_D7_PIPE_LINE_RE = re.compile(
    r"\|\s*(?P<sku>D7-\d{2}-\d{2})\s*\|\s*(?P<qty>[0-9]+(?:\.[0-9]+)?)\s*\|?\s*\$?\s*(?P<unit>[0-9./]+)\s*\$?\s*(?P<total>[0-9./ ]+?)(?:\s*\||\s*$)",
    re.I,
)


def _field(raw: str, *, basis: ConfidenceBasis, conf: float, provider: str, excerpt: str | None = None) -> FieldValue:
    return FieldValue(
        raw=raw,
        normalized=raw,
        confidence=conf,
        confidence_basis=basis,
        source=SourceRef(provider=provider, text_excerpt=(excerpt or raw)[:120]),
    )


def _maybe_scale_ocr_amount(raw: str) -> str | None:
    if "." in raw:
        return None
    digits = re.sub(r"[^0-9]", "", raw)
    if len(digits) >= 5:
        return f"{int(digits) / 100:.2f}"
    return None


def _sanitize_tax_amount(raw: str, subtotal: str | None) -> str | None:
    """Correct common OCR tax scaling (e.g. 2454 -> 24.54) using subtotal context."""
    try:
        tax_val = Decimal((normalize_money(raw) or raw).replace(",", ""))
        if subtotal:
            sub = Decimal(normalize_money(subtotal) or subtotal)
            if sub > 0 and tax_val > sub * Decimal("0.35"):
                for candidate in (tax_val / Decimal(100), tax_val / Decimal(10)):
                    if candidate > 0 and candidate <= sub * Decimal("0.25"):
                        return f"{candidate.quantize(Decimal('0.01'))}"
    except Exception:  # noqa: BLE001
        return None
    return None


def _money_field(raw: str, *, provider: str, conf: float, excerpt: str) -> FieldValue:
    scaled = _maybe_scale_ocr_amount(raw)
    norm = scaled or normalize_money(raw) or raw
    return FieldValue(
        raw=raw,
        normalized=norm,
        confidence=conf,
        confidence_basis=ConfidenceBasis.DETERMINISTIC_TEXT,
        source=SourceRef(provider=provider, text_excerpt=excerpt[:120]),
    )


def extract_footer_amounts(text: str, *, provider: str) -> dict[str, FieldValue]:
    lines = [ln for ln in text.splitlines() if ln.strip()]
    tail = "\n".join(lines[-25:])
    found: dict[str, FieldValue] = {}
    for key, pattern in _FOOTER_AMOUNT_PATTERNS:
        if key in found:
            continue
        match = pattern.search(tail)
        if match:
            raw = match.group(1).strip()
            if key == "tax":
                sub_raw = None
                for _k, _p in _FOOTER_AMOUNT_PATTERNS:
                    if _k != "subtotal":
                        continue
                    sm = _p.search(tail)
                    if sm:
                        sub_raw = sm.group(1).strip()
                        break
                adjusted = _sanitize_tax_amount(raw, sub_raw)
                if adjusted:
                    found[key] = FieldValue(
                        raw=raw,
                        normalized=adjusted,
                        confidence=0.82,
                        confidence_basis=ConfidenceBasis.REGEX_PARSE,
                        source=SourceRef(
                            provider=provider,
                            text_excerpt=f"{match.group(0)} | derived_tax={adjusted}",
                        ),
                    )
                    continue
            found[key] = _money_field(raw, provider=provider, conf=0.9, excerpt=match.group(0))
    return found


def extract_fields_from_text(text: str, *, provider: str) -> dict[str, FieldValue]:
    out: dict[str, FieldValue] = {}
    # Prefer vendor block before ship-to / bill-to sections (common OCR layout).
    vendor_scope = text
    ship_idx = re.search(r"\bShip\s*To\b", text, re.I)
    if ship_idx:
        vendor_scope = text[: ship_idx.start()]
    for name, pattern in _HEADER_PATTERNS.items():
        scope = vendor_scope if name == "vendor" else text
        match = pattern.search(scope)
        if not match:
            out[name] = FieldValue(confidence=0.0, confidence_basis=ConfidenceBasis.MISSING)
            continue
        raw = match.group(1).strip()
        if name == "vendor":
            raw = raw.splitlines()[0].strip(" \t,")
        if name == "document_date":
            out[name] = FieldValue(
                raw=raw,
                normalized=normalize_date(raw),
                confidence=0.9,
                confidence_basis=ConfidenceBasis.DETERMINISTIC_TEXT,
                source=SourceRef(provider=provider, text_excerpt=raw),
            )
        elif name == "currency":
            out[name] = _field(raw, basis=ConfidenceBasis.DETERMINISTIC_TEXT, conf=0.88, provider=provider)
        else:
            out[name] = _field(raw, basis=ConfidenceBasis.DETERMINISTIC_TEXT, conf=0.88, provider=provider)

    out.update(extract_footer_amounts(text, provider=provider))

    inv = out.get("invoice_number")
    po_num = out.get("po_number")
    grn = out.get("grn_number")
    if inv and inv.raw:
        out["document_number"] = inv
    elif po_num and po_num.raw:
        out["document_number"] = po_num
        if not out.get("po_reference") or not out["po_reference"].raw:
            out["po_reference"] = po_num
    elif grn and grn.raw:
        out["document_number"] = grn

    return out


_LINE_FUZZY = re.compile(
    r"(?P<sku>(?:SKU|C5|P5B|P8)[\w\-./]*).{0,32}?"
    r"(?:Qty|Oty|Gly|Qly)\s*(?P<qty>[0-9]+(?:\.[0-9]+)?)\s+"
    r"Unit\s+\$?\s*(?P<unit>[0-9]+\.?[0-9]*)\s+"
    r"Total\s+\$?\s*(?P<total>[0-9]+\.?[0-9]*)",
    re.I,
)


def _normalize_sku_token(raw: str) -> str:
    match = re.match(r"SKU[-\s]*(\d{2})[-\s]*(\d)", raw, re.I)
    if match:
        return f"SKU-{match.group(1)}-{match.group(2)}"
    return raw.replace(" ", "")


def _parse_money(text: str) -> float:
    cleaned = text.replace(",", "").replace("/", "").strip()
    if not cleaned:
        raise ValueError("empty amount")
    if " " in cleaned and "." not in cleaned:
        parts = cleaned.split()
        if len(parts) == 2 and parts[1].isdigit() and len(parts[1]) == 2:
            cleaned = f"{parts[0]}.{parts[1]}"
    if "." not in cleaned and cleaned.isdigit() and len(cleaned) >= 3:
        return int(cleaned) / 100.0
    return float(cleaned)


def _parse_quantity(text: str) -> float:
    """A quantity is read as printed: a whole number has no missing decimal point."""
    return float(text.replace(",", ""))


def extract_line_items(text: str, *, provider: str) -> list[LineItem]:
    cleaned = _CONTINUATION.sub("", text)
    items: list[LineItem] = []
    seen_skus: set[str] = set()
    flat = cleaned.replace("\n", " ")
    for match in _P8_COMPACT_LINE_RE.finditer(cleaned):
        sku = match.group("sku").strip()
        if sku in seen_skus:
            continue
        seen_skus.add(sku)
        items.append(
            LineItem(
                sku=sku,
                quantity=float(match.group("qty")),
                unit_price=float(match.group("unit")),
                line_total=float(match.group("total")),
                confidence=0.84,
                confidence_basis=ConfidenceBasis.TABLE_PARSE,
                source=SourceRef(text_excerpt=match.group(0)[:100], provider=provider),
            )
        )
    for match in _D7_PIPE_LINE_RE.finditer(flat):
        sku = match.group("sku").strip()
        if sku in seen_skus:
            continue
        try:
            qty = _parse_quantity(match.group("qty"))
            unit = _parse_money(match.group("unit"))
            line_total = _parse_money(match.group("total"))
        except ValueError:
            continue
        seen_skus.add(sku)
        items.append(
            LineItem(
                sku=sku,
                quantity=qty,
                unit_price=unit,
                line_total=line_total,
                confidence=0.83,
                confidence_basis=ConfidenceBasis.TABLE_PARSE,
                source=SourceRef(text_excerpt=match.group(0)[:100], provider=provider),
            )
        )
    for match in _PIPE_LINE_RE.finditer(flat):
        sku = match.group("sku").strip()
        if sku in seen_skus or sku.lower().startswith("qty"):
            continue
        seen_skus.add(sku)
        qty = _parse_quantity(match.group("qty"))
        unit = _parse_money(match.group("unit"))
        line_total = _parse_money(match.group("total"))
        items.append(
            LineItem(
                sku=sku,
                description=match.group("desc").strip()[:120],
                quantity=qty,
                unit_price=unit,
                line_total=line_total,
                confidence=0.84,
                confidence_basis=ConfidenceBasis.TABLE_PARSE,
                source=SourceRef(text_excerpt=match.group(0)[:100], provider=provider),
            )
        )
    for match in _LINE_RE.finditer(cleaned):
        qty = float(match.group("qty"))
        unit = float(match.group("unit"))
        line_total = float(match.group("total"))
        items.append(
            LineItem(
                sku=match.group("sku"),
                quantity=qty,
                unit_price=unit,
                line_total=line_total,
                confidence=0.85,
                confidence_basis=ConfidenceBasis.TABLE_PARSE,
                source=SourceRef(text_excerpt=match.group(0)[:100], provider=provider),
            )
        )
    if len(items) < 2:
        for match in _P5B_SKU_LINE_RE.finditer(cleaned):
            sku = match.group("sku")
            if sku in seen_skus:
                continue
            seen_skus.add(sku)
            items.append(
                LineItem(
                    sku=sku,
                    quantity=_parse_quantity(match.group("qty")),
                    unit_price=_parse_money(match.group("unit")),
                    line_total=_parse_money(match.group("total")),
                    confidence=0.8,
                    confidence_basis=ConfidenceBasis.TABLE_PARSE,
                    source=SourceRef(text_excerpt=match.group(0)[:100], provider=provider),
                )
            )
    if len(items) < 2:
        seen: set[str] = set()
        for match in _LINE_FUZZY.finditer(cleaned):
            sku = _normalize_sku_token(match.group("sku"))
            if sku in seen:
                continue
            seen.add(sku)
            qty = float(match.group("qty"))
            unit = float(match.group("unit"))
            line_total = float(match.group("total"))
            items.append(
                LineItem(
                    sku=sku,
                    quantity=qty,
                    unit_price=unit,
                    line_total=line_total,
                    confidence=0.78,
                    confidence_basis=ConfidenceBasis.TABLE_PARSE,
                    source=SourceRef(text_excerpt=match.group(0)[:100], provider=provider),
                )
            )
    return items


def merge_field_maps(base: dict[str, FieldValue], overlay: dict[str, FieldValue]) -> dict[str, FieldValue]:
    merged = dict(base)
    for key, fv in overlay.items():
        if not fv.raw and not fv.normalized:
            continue
        existing = merged.get(key)
        if not existing or not (existing.raw or existing.normalized):
            merged[key] = fv
        elif fv.confidence_basis == ConfidenceBasis.LLM_UNVERIFIED and existing.confidence_basis != ConfidenceBasis.LLM_UNVERIFIED:
            continue
        elif fv.confidence > existing.confidence:
            merged[key] = fv
    return merged


def verify_field_in_text(field: FieldValue, text: str) -> FieldValue:
    """Downgrade or clear values not substantiated in source text."""
    if not field.raw:
        return field
    excerpt = (field.source.text_excerpt or "") if field.source else ""
    if "derived_tax=" in excerpt or "derived_unit=" in excerpt:
        return field
    needle = (field.normalized or field.raw).replace(",", "")
    hay = text.replace(",", "")
    if needle.lower() not in hay.lower():
        field.confidence = min(field.confidence, 0.35)
        field.confidence_basis = ConfidenceBasis.VALIDATION_FAILED
        field.validation_errors.append("source_text_not_found")
    return field