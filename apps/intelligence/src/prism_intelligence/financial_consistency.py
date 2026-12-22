"""Deterministic money-field recovery and rollup explanation — no invented amounts."""

from __future__ import annotations

import re
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from prism_intelligence.representation import ConfidenceBasis, FieldValue, LineItem, SourceRef

_CENT = Decimal("0.01")
_LINE_SUM_TOL = Decimal("0.15")
_TOTAL_TOL = Decimal("0.05")
_ROLLUP_TOL = Decimal("2.50")

_FOOTER_CANDIDATE_RES: list[tuple[str, re.Pattern[str]]] = [
    ("subtotal", re.compile(r"Sub\s*Total\s*[:\-]?\s*\$?\s*([0-9,]+\.?[0-9]*)", re.I)),
    ("subtotal", re.compile(r"Subtotal\s*[:\-]?\s*\$?\s*([0-9,]+\.?[0-9]*)", re.I)),
    ("tax", re.compile(r"(?:Sales\s*)?Tax\s*(?:\([^)]+\))?\s*[:\-]?\s*\$?\s*([0-9,]+\.?[0-9]*)", re.I)),
    ("discount", re.compile(r"(?:Discount|Rebate)\s*[:\-]?\s*\$?\s*([0-9,]+\.?[0-9]*)", re.I)),
    ("freight", re.compile(r"(?:Freight|Shipping|Delivery)\s*[:\-]?\s*\$?\s*([0-9,]+\.?[0-9]*)", re.I)),
    ("total", re.compile(r"Amount\s*Due\s*[:\-]?\s*\$?\s*([0-9,]+\.?[0-9]*)", re.I)),
    ("total", re.compile(r"Grand\s*Total\s*[:\-]?\s*\$?\s*([0-9,]+\.?[0-9]*)", re.I)),
    ("total", re.compile(r"Total\s*Due\s*[:\-]?\s*\$?\s*([0-9,]+\.?[0-9]*)", re.I)),
    ("total", re.compile(r"Balance\s*Due\s*[:\-]?\s*\$?\s*([0-9,]+\.?[0-9]*)", re.I)),
]


def _q(value: Decimal) -> Decimal:
    return value.quantize(_CENT, rounding=ROUND_HALF_UP)


def _money_decimal(raw: str | None) -> Decimal | None:
    if not raw:
        return None
    try:
        return _q(Decimal(str(raw).replace(",", "").replace("$", "")))
    except Exception:  # noqa: BLE001
        return None


def _fv_amount(fv: FieldValue | None) -> Decimal | None:
    if not fv:
        return None
    return _money_decimal(fv.normalized or fv.raw)


def _money_field_from_match(
    key: str,
    raw: str,
    *,
    provider: str,
    excerpt: str,
    basis: ConfidenceBasis = ConfidenceBasis.REGEX_PARSE,
    conf: float = 0.88,
) -> FieldValue:
    norm = str(_money_decimal(raw) or raw)
    return FieldValue(
        raw=raw,
        normalized=norm,
        confidence=conf,
        confidence_basis=basis,
        source=SourceRef(provider=provider, text_excerpt=excerpt[:120]),
    )


def _collect_footer_candidates(text: str, *, provider: str) -> dict[str, list[FieldValue]]:
    tail = "\n".join([ln for ln in text.splitlines() if ln.strip()][-30:])
    found: dict[str, list[FieldValue]] = {}
    for key, pattern in _FOOTER_CANDIDATE_RES:
        for match in pattern.finditer(tail):
            raw = match.group(1).strip()
            fv = _money_field_from_match(key, raw, provider=provider, excerpt=match.group(0))
            found.setdefault(key, []).append(fv)
    return found


def normalize_line_item_math(lines: list[LineItem]) -> list[LineItem]:
    """Fill a missing line total from qty x unit price. Printed values are never overwritten."""
    out: list[LineItem] = []
    for row in lines:
        if row.line_total is None and row.quantity is not None and row.unit_price is not None:
            total = _q(Decimal(str(row.quantity)) * Decimal(str(row.unit_price)))
            row = row.model_copy(update={"line_total": float(total)})
        out.append(row)
    return out


def line_extended_sum(lines: list[LineItem]) -> Decimal:
    total = Decimal("0")
    for row in lines:
        if row.quantity is not None and row.unit_price is not None:
            total += Decimal(str(row.quantity)) * Decimal(str(row.unit_price))
        elif row.line_total is not None:
            total += Decimal(str(row.line_total))
    return _q(total)


def explain_rollup_gap(
    *,
    line_sum: Decimal,
    subtotal: Decimal | None,
    tax: Decimal | None,
    total: Decimal | None,
    discount: Decimal | None,
    freight: Decimal | None,
) -> str | None:
    """Return explanation token when footer gap is plausibly explained — never alters amounts."""
    if total is None:
        return None
    if discount and subtotal is not None and abs((subtotal - discount + (tax or Decimal(0))) - total) <= _TOTAL_TOL:
        return "explained_by_discount"
    if freight and subtotal is not None and tax is not None:
        if abs((subtotal + tax + freight) - total) <= _ROLLUP_TOL:
            return "explained_by_freight"
    if subtotal is not None and tax is not None and abs((subtotal + tax) - total) <= _TOTAL_TOL:
        return "rounding_only"
    if subtotal is not None and abs(line_sum - subtotal) <= _LINE_SUM_TOL:
        if tax is not None and abs((line_sum + tax) - total) <= _ROLLUP_TOL:
            return "rounding_only"
    return None


def recover_money_fields(
    fields: dict[str, FieldValue],
    lines: list[LineItem],
    text: str,
    *,
    provider: str = "financial_recovery",
) -> tuple[dict[str, FieldValue], list[LineItem], dict[str, Any]]:
    """Select consistent money fields from evidence; record recovery metadata."""
    lines = normalize_line_item_math(lines)
    candidates = _collect_footer_candidates(text, provider=provider)
    meta: dict[str, Any] = {"actions": [], "rollup_explanation": None}
    out = dict(fields)

    for key in ("discount", "freight"):
        if key not in out and candidates.get(key):
            out[key] = candidates[key][-1]
            meta["actions"].append(f"attached_{key}")

    line_sum = line_extended_sum(lines)
    sub = _fv_amount(out.get("subtotal"))
    tax = _fv_amount(out.get("tax"))
    tot = _fv_amount(out.get("total"))
    disc = _fv_amount(out.get("discount"))
    fr = _fv_amount(out.get("freight"))

    # Prefer grand-total labels over ambiguous footer totals when multiple candidates exist.
    if candidates.get("total") and len(candidates["total"]) > 1:
        best = candidates["total"][-1]
        if tot is None or _fv_amount(out.get("total")) != _money_decimal(best.normalized):
            if tot is None or (best.source and "Grand" in (best.source.text_excerpt or "")):
                out["total"] = best
                meta["actions"].append("total_candidate_grand_or_last")
                tot = _fv_amount(best)

    # Resolve subtotal+tax=total by picking footer candidates that appear in text together.
    if tot is not None and text:
        subs = candidates.get("subtotal") or ([] if sub is None else [out["subtotal"]])
        taxes = candidates.get("tax") or ([] if tax is None else [out["tax"]])
        if not subs and sub is not None:
            subs = [out["subtotal"]]
        if not taxes and tax is not None:
            taxes = [out["tax"]]
        chosen = None
        for s_c in subs:
            s_v = _fv_amount(s_c)
            if s_v is None:
                continue
            for t_c in taxes:
                t_v = _fv_amount(t_c)
                if t_v is None:
                    continue
                if abs((s_v + t_v) - tot) <= _TOTAL_TOL:
                    chosen = (s_c, t_c)
                    break
            if chosen:
                break
        if chosen:
            if sub is None or abs((_fv_amount(out.get("subtotal")) or Decimal(0)) + (tax or Decimal(0)) - tot) > _TOTAL_TOL:
                out["subtotal"], out["tax"] = chosen
                meta["actions"].append("subtotal_tax_pair_for_total")
                sub, tax = _fv_amount(chosen[0]), _fv_amount(chosen[1])

    # Tax as residual only when total and subtotal are sourced in text and residual matches a tax line.
    if tax is None and sub is not None and tot is not None and sub < tot:
        residual = _q(tot - sub)
        res_str = str(residual)
        for t_c in candidates.get("tax") or []:
            if _fv_amount(t_c) == residual:
                out["tax"] = t_c
                meta["actions"].append("tax_matched_residual")
                tax = residual
                break
        if tax is None and re.search(rf"Tax\s*[:\-]?\s*\$?\s*{re.escape(res_str)}", text, re.I):
            out["tax"] = _money_field_from_match("tax", res_str, provider=provider, excerpt=f"Tax {res_str}")
            meta["actions"].append("tax_from_residual_text")
            tax = residual

    sub = _fv_amount(out.get("subtotal"))
    tax = _fv_amount(out.get("tax"))
    tot = _fv_amount(out.get("total"))
    disc = _fv_amount(out.get("discount"))
    fr = _fv_amount(out.get("freight"))
    meta["rollup_explanation"] = explain_rollup_gap(
        line_sum=line_sum,
        subtotal=sub,
        tax=tax,
        total=tot,
        discount=disc,
        freight=fr,
    )
    return out, lines, meta