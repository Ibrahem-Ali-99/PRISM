"""Evidence-based field confidence — no arbitrary or LLM-only auto-pass scores."""

from __future__ import annotations

from typing import Any

from prism_intelligence.representation import (
    ConfidenceBasis,
    FieldValue,
    LineItem,
    UnifiedDocumentRepresentation,
)

# Anchors derived from method reliability; adjusted only by verifiable signals below.
_BASIS_ANCHOR: dict[ConfidenceBasis, float] = {
    ConfidenceBasis.DETERMINISTIC_TEXT: 0.92,
    ConfidenceBasis.REGEX_PARSE: 0.86,
    ConfidenceBasis.TABLE_PARSE: 0.82,
    ConfidenceBasis.OCR_LAYOUT: 0.78,
    ConfidenceBasis.LLM_UNVERIFIED: 0.48,
    ConfidenceBasis.MISSING: 0.0,
    ConfidenceBasis.VALIDATION_FAILED: 0.22,
}

_LLM_BASIS = ConfidenceBasis.LLM_UNVERIFIED
_MAX_LLM_AUTO = 0.62


def _ocr_token_anchor(source: dict[str, Any] | None) -> float | None:
    if not source:
        return None
    excerpt = source.get("text_excerpt") or ""
    provider = (source.get("provider") or "").lower()
    if "ocr" not in provider and "tesseract" not in provider and "paddle" not in provider:
        return None
    # OCR layout attaches bbox+excerpt; token-level mean may be stored on source metadata.
    meta = source.get("ocr_token_confidence_mean")
    if meta is not None:
        try:
            return max(0.0, min(1.0, float(meta)))
        except (TypeError, ValueError):
            pass
    if excerpt.strip():
        return 0.76
    return 0.68


def score_field_value(
    fv: FieldValue,
    *,
    financial_totals_consistent: bool | None = None,
    provider_count: int = 1,
    normalized_agreement: bool = False,
) -> float:
    """Compute effective confidence from basis, source, validation, and cross-signal checks."""
    if not (fv.raw or fv.normalized):
        return 0.0
    if fv.confidence_basis == ConfidenceBasis.MISSING:
        return 0.0

    basis = fv.confidence_basis
    score = _BASIS_ANCHOR.get(basis, 0.5)

    if basis == _LLM_BASIS:
        score = min(score, _MAX_LLM_AUTO)
    elif fv.confidence > 0 and fv.confidence < score:
        # Preserve stronger deterministic scores when already set (e.g. money parse).
        score = max(score * 0.85, min(fv.confidence, score))

    src_dump = fv.source.model_dump() if fv.source else None
    ocr_adj = _ocr_token_anchor(src_dump)
    if ocr_adj is not None and basis in {ConfidenceBasis.OCR_LAYOUT, ConfidenceBasis.TABLE_PARSE}:
        score = (score * 0.55) + (ocr_adj * 0.45)

    if fv.validation_errors:
        if any("required_missing" in e or e == "not_found_in_source_text" for e in fv.validation_errors):
            score = min(score, _BASIS_ANCHOR[ConfidenceBasis.VALIDATION_FAILED])
        else:
            score *= 0.85

    if provider_count >= 2 and normalized_agreement and basis != _LLM_BASIS:
        score = min(1.0, score + 0.06)

    if financial_totals_consistent is True and basis != _LLM_BASIS:
        score = min(1.0, score + 0.05)

    if basis == _LLM_BASIS:
        score = min(score, _MAX_LLM_AUTO)

    return round(max(0.0, min(1.0, score)), 4)


def _financial_totals_consistent(fields: dict[str, FieldValue]) -> bool | None:
    from decimal import Decimal, InvalidOperation

    def amt(name: str) -> Decimal | None:
        fv = fields.get(name)
        if not fv or not (fv.normalized or fv.raw):
            return None
        try:
            return Decimal((fv.normalized or fv.raw).replace(",", "").replace("$", ""))
        except InvalidOperation:
            return None

    sub, tax, tot = amt("subtotal"), amt("tax"), amt("total")
    if sub is None or tax is None or tot is None:
        return None
    return abs((sub + tax) - tot) <= Decimal("0.05")


def enrich_representation_confidence(doc: UnifiedDocumentRepresentation) -> None:
    """Mutate field and line confidences in place before serialization."""
    provider_count = len(doc.processing.providers_used) or 1
    fin_ok = _financial_totals_consistent(doc.fields)

    # Agreement: same normalized value from more than one basis type.
    norm_by_val: dict[str, set[str]] = {}
    for fv in doc.fields.values():
        norm = (fv.normalized or fv.raw or "").strip().lower()
        if norm:
            norm_by_val.setdefault(norm, set()).add(fv.confidence_basis.value)

    for key, fv in doc.fields.items():
        norm = (fv.normalized or fv.raw or "").strip().lower()
        agree = len(norm_by_val.get(norm, set())) >= 2 if norm else False
        fv.confidence = score_field_value(
            fv,
            financial_totals_consistent=fin_ok,
            provider_count=provider_count,
            normalized_agreement=agree,
        )

    for row in doc.line_items:
        basis = row.confidence_basis
        score = _BASIS_ANCHOR.get(basis, 0.5)
        if basis == _LLM_BASIS:
            score = min(score, _MAX_LLM_AUTO)
        row.confidence = round(score, 4)


def enrich_review_payload_fields(payload: dict[str, Any]) -> dict[str, Any]:
    """Re-score fields dict on an API review payload (post-extraction)."""
    fields = payload.get("fields") or {}
    fin_ok = None
    try:
        from decimal import Decimal, InvalidOperation

        def a(k: str) -> Decimal | None:
            raw = fields.get(k) or {}
            v = raw.get("normalized") or raw.get("value") or raw.get("raw")
            if not v:
                return None
            try:
                return Decimal(str(v).replace(",", "").replace("$", ""))
            except InvalidOperation:
                return None

        s, t, tot = a("subtotal"), a("tax"), a("total")
        if s is not None and t is not None and tot is not None:
            fin_ok = abs((s + t) - tot) <= Decimal("0.05")
    except Exception:  # noqa: BLE001
        fin_ok = None

    providers = payload.get("providers_used") or []
    pc = len(providers) or 1
    out_fields: dict[str, Any] = {}
    for name, raw in fields.items():
        if not isinstance(raw, dict):
            out_fields[name] = raw
            continue
        fv = FieldValue(
            raw=raw.get("raw"),
            normalized=raw.get("normalized") or raw.get("value"),
            confidence=float(raw.get("confidence") or 0),
            confidence_basis=ConfidenceBasis(raw.get("confidence_basis") or ConfidenceBasis.MISSING.value),
            validation_errors=list(raw.get("validation_errors") or []),
        )
        score = score_field_value(fv, financial_totals_consistent=fin_ok, provider_count=pc)
        merged = {**raw, "confidence": score, "confidence_evidence": {
            "basis": fv.confidence_basis.value,
            "financial_totals_consistent": fin_ok,
            "providers_used_count": pc,
        }}
        out_fields[name] = merged
    payload["fields"] = out_fields
    return payload