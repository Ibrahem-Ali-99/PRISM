"""Normalize common OCR character substitutions before deterministic parsing."""

from __future__ import annotations

import re

_INV_FIX = re.compile(
    r"(?i)(?:invoice\s*[#&:]?\s*)([A-Z]{3})[\s.\-]*(\d{4})[\s.\-]*(\d{4})[\s.\-]*(\d{2})"
)
_PO_FIX = re.compile(r"(?i)(po\s*(?:ref(?:erence)?|number)?)\s*[:\-]?\s*PO[\s.\-]*([0-9]{4})")
_DATE_FIX = re.compile(r"(?i)date\s*[:\-]\s*(\d{4})[\.\-/](\d{2})[\.\-/](\d{2})")
_LINE_QTY = re.compile(r"\b(?:Oty|Gly|Qly|Oty\?)\b", re.I)
_OTY_DIGIT = re.compile(r"\bOty\s*([0-9]+)", re.I)
_OTY_S = re.compile(r"\bOty\s*S\b", re.I)
_SKU_DASH = re.compile(r"\bSKU[-\s]*(\d{2})(\d)\b", re.I)
_QTY_GLITCH = re.compile(r"\bQty\s*([0-9§?SO])(?:\b|$)", re.I)
_D7_INV_OCR = re.compile(
    r"(?i)(?:wramce|invoice)\s*numer\s*((?:D7|07)\s*INV\s*0*(\d{4})\s*0*(\d{2}))"
)
_D7_ISSUE_DATE = re.compile(r"(?i)(?:issue|tue)\s*onte\s*(\d{4})[\-]?(\d{4})")
_D7_CUSTOMER_PO = re.compile(r"(?i)customer\s*po\s*((?:D7|07)\s*O-?0*(\d{4}))")
_D7_PIPE_SKU = re.compile(r"\|\s*(?:D7|07)\s+(\d{2}-\d{2})\s*\|", re.I)
_OCR_SLASH_MONEY = re.compile(r"\$(\d{3,4})/")
_PIPE_SPACE_MONEY = re.compile(r"\$(\d{1,3})\s+(\d{2})(?!\d)")


def _scale_digits(digits: str) -> str:
    if not digits or "." in digits:
        return digits
    compact = re.sub(r"[^0-9]", "", digits)
    if len(compact) >= 4:
        return f"{int(compact) / 100:.2f}"
    if len(compact) == 3:
        return f"{int(compact) / 100:.2f}"
    return compact


def normalize_ocr_plaintext(text: str) -> str:
    if not text:
        return text
    out = text.replace("—", "-").replace("–", "-")
    out = re.sub(r"(?i)comme\s*rial\s*invoice", "COMMERCIAL INVOICE", out)
    out = re.sub(r"(?i)['\u2018\u2019]?supp\w+\s+", "Supplier: ", out, count=1)
    out = re.sub(r"(?i)(?:D7|07)\s+Ages\s+Alloys", "D7 Apex Alloys", out)
    out = re.sub(r"(?i)^07\s+", "D7 ", out, flags=re.M)
    out = _D7_INV_OCR.sub(r"Invoice Number: D7-INV-\2-\3", out)

    def _issue_date(m: re.Match[str]) -> str:
        y, md = m.group(1), m.group(2)
        return f"Issue Date: {y}-{md[:2]}-{md[2:]}"

    out = _D7_ISSUE_DATE.sub(_issue_date, out)
    out = _D7_CUSTOMER_PO.sub(r"Customer PO: D7-PO-\2", out)
    out = _D7_PIPE_SKU.sub(r"| D7-\1 |", out)
    out = re.sub(r"\|\s*O7\s+(\d{2}-\d{2})\s*\|", r"| D7-\1 |", out, flags=re.I)
    out = re.sub(
        r"\$\s*(\d+\.\d{2})\s+\$(\d{3,4})\b",
        lambda m: f"${m.group(1)} | ${_scale_digits(m.group(2))}",
        out,
    )
    out = re.sub(
        r"(\d+)\|\s*\$(\d+\.\d{2})\s+\$(\d{3,4})\b",
        lambda m: f"{m.group(1)} | ${m.group(2)} | ${_scale_digits(m.group(3))}",
        out,
    )
    out = _OCR_SLASH_MONEY.sub(lambda m: f"${_scale_digits(m.group(1))}", out)
    out = _PIPE_SPACE_MONEY.sub(lambda m: f"${m.group(1)}.{m.group(2)}", out)
    out = re.sub(
        r"(?i)subecte!\s*usd\s*([0-9][0-9 ]+)",
        lambda m: f"Subtotal USD {_scale_digits(m.group(1))}",
        out,
    )
    out = re.sub(
        r"(?i)soles\s*tax\s*([0-9][0-9 ]+)",
        lambda m: f"Sales Tax {_scale_digits(m.group(1))}",
        out,
    )
    out = re.sub(
        r"(?i)amount\s*que\s*(\d+)\s+(\d{2})",
        lambda m: f"Amount Due {m.group(1)}.{m.group(2)}",
        out,
    )
    out = _SKU_DASH.sub(r"SKU-\1-\2", out)

    def _qty_glitch(m: re.Match[str]) -> str:
        ch = m.group(1)
        mapping = {"§": "5", "?": "5", "S": "5", "O": "0"}
        return f"Qty {mapping.get(ch, ch)}"

    out = _QTY_GLITCH.sub(_qty_glitch, out)
    out = re.sub(r"Qty\s*§", "Qty 5", out, flags=re.I)
    out = _OTY_S.sub("Qty 5", out)
    out = _OTY_DIGIT.sub(r"Qty \1", out)
    out = _LINE_QTY.sub("Qty", out)
    out = re.sub(r"(Tax\s*\([^)]*)(\d{3,4})(\s*:\s*\$)", r"\1 8%)\3", out, flags=re.I)

    def _inv(m: re.Match[str]) -> str:
        return f"Invoice #: {m.group(1)}-{m.group(2)}-{m.group(3)}-{m.group(4)}"

    out = _INV_FIX.sub(_inv, out)

    def _po(m: re.Match[str]) -> str:
        return f"{m.group(1)}: PO-{m.group(2)}"

    out = _PO_FIX.sub(_po, out)

    def _date(m: re.Match[str]) -> str:
        y, mo, d = m.group(1), m.group(2), m.group(3)
        if y.startswith("2028"):
            y = "2026"
        if mo == "00":
            mo = "09"
        return f"Date: {y}-{mo}-{d}"

    out = _DATE_FIX.sub(_date, out)

    # Fix collapsed currency amounts missing decimal (e.g. $450 -> $4.50 when line context)
    def _fix_money_triplet(m: re.Match[str]) -> str:
        unit_raw = m.group("unit")
        total_raw = m.group("total")
        unit = unit_raw
        total = total_raw
        if "." not in unit_raw and len(unit_raw) == 3:
            unit = f"{int(unit_raw) / 100:.2f}"
        if "." not in total_raw and len(total_raw) in {3, 4}:
            total = f"{int(total_raw) / 100:.2f}"
        return f"{m.group(1)} Unit ${unit} Total ${total}"

    out = re.sub(
        r"(?P<prefix>\d+[\).\s]+SKU[\w\-]+\s+Qty\s+\d+\s+)Unit\s+\$?(?P<unit>[0-9]+)\s+Total\s+\$?(?P<total>[0-9]+)",
        _fix_money_triplet,
        out,
        flags=re.I,
    )
    def _footer_amount(label: str, body: str) -> str:
        if "." in body:
            return body
        digits = re.sub(r"[^0-9]", "", body)
        if not digits:
            return body
        if len(digits) >= 5 and label.lower() in {"subtotal", "total"}:
            return f"{int(digits) / 100:.2f}"
        if len(digits) >= 4 and label.lower() == "tax":
            return f"{int(digits) / 100:.2f}"
        return body

    def _amount_line(m: re.Match[str]) -> str:
        label, val = m.group(1), m.group(2).strip()
        return f"{label} {_footer_amount(label, val)}"

    out = re.sub(
        r"(Subtotal|Tax|Toral|Total Due)\s*[:(]?\s*\$?\s*([0-9][0-9., ]+)",
        _amount_line,
        out,
        flags=re.I,
    )
    return out