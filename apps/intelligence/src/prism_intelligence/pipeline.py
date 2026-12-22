from __future__ import annotations

import os
import time
from pathlib import Path

try:
    import psutil
except ImportError:  # pragma: no cover
    psutil = None  # type: ignore[assignment]

from prism_intelligence.classifier import classify_document
from prism_intelligence.extractors.deterministic import (
    extract_fields_from_text,
    extract_line_items,
    merge_field_maps,
    verify_field_in_text,
)
from prism_intelligence.extractors.ocr_router import extract_text_with_ocr
from prism_intelligence.extractors.ollama_provider import (
    extract_structured_with_ollama,
    extract_with_ollama,
)
from prism_intelligence.extractors.pdfplumber_provider import extract_with_pdfplumber, profile_pdf
from prism_intelligence.representation import (
    DocumentType,
    ProcessingMetadata,
    UnifiedDocumentRepresentation,
)
from prism_intelligence.financial_consistency import recover_money_fields
from prism_intelligence.validation import validate_representation

CriticalFields = ["vendor", "invoice_number", "po_reference", "total", "document_number", "subtotal", "tax"]


def _peak_rss_mb() -> float | None:
    if not psutil:
        return None
    return round(psutil.Process().memory_info().rss / (1024 * 1024), 2)


def _currency_from_fields(fields: dict) -> str | None:
    fv = fields.get("currency")
    if fv and (fv.normalized or fv.raw):
        return fv.normalized or fv.raw
    return None


def _apply_text_verification(fields: dict, text: str) -> dict:
    if not text.strip():
        return fields
    return {k: verify_field_in_text(v, text) for k, v in fields.items()}


def run_provider(path: Path, provider: str) -> UnifiedDocumentRepresentation:
    log: list[str] = [f"benchmark_provider:{provider}"]
    if provider == "pdfplumber":
        if path.suffix.lower() != ".pdf":
            return validate_representation(
                UnifiedDocumentRepresentation(
                    processing=ProcessingMetadata(
                        providers_used=["pdfplumber"],
                        primary_method="deterministic",
                        failures=["non_pdf_input"],
                        routing_log=log,
                    ),
                    needs_review=True,
                )
            )
        text, fields, lines, latency, profile = extract_with_pdfplumber(path)
        fields = _apply_text_verification(fields, text)
        doc_type, cls_conf = classify_document(text)
        return validate_representation(
            UnifiedDocumentRepresentation(
                document_type=doc_type,
                classification_confidence=cls_conf,
                fields=fields,
                line_items=lines,
                currency=_currency_from_fields(fields),
                processing=ProcessingMetadata(
                    providers_used=["pdfplumber"],
                    primary_method="deterministic",
                    latency_ms=latency,
                    routed_to_ocr=not profile.get("has_usable_text", True),
                    routing_log=log,
                ),
            )
        )
    if provider == "docling":
        text, fields, lines, latency, ocr_name, log2 = extract_text_with_ocr(path)
        log.extend(log2)
        fields = _apply_text_verification(fields, text)
        doc_type, cls_conf = classify_document(text)
        return validate_representation(
            UnifiedDocumentRepresentation(
                document_type=doc_type,
                classification_confidence=cls_conf,
                fields=fields,
                line_items=lines,
                currency=_currency_from_fields(fields),
                processing=ProcessingMetadata(
                    providers_used=[ocr_name],
                    primary_method="ocr",
                    latency_ms=latency,
                    routed_to_ocr=True,
                    routing_log=log,
                    failures=[] if text.strip() else ["ocr_no_text"],
                ),
            )
        )
    if provider == "ollama":
        doc_type, fields, lines, latency = extract_structured_with_ollama(path)
        cls_conf = 0.5 if doc_type != DocumentType.AMBIGUOUS else 0.3
        return validate_representation(
            UnifiedDocumentRepresentation(
                document_type=doc_type,
                classification_confidence=cls_conf,
                fields=fields,
                line_items=lines,
                currency=_currency_from_fields(fields),
                needs_review=True,
                processing=ProcessingMetadata(
                    providers_used=["ollama_vision"],
                    primary_method="multimodal",
                    latency_ms=latency,
                    routed_to_multimodal=True,
                    ollama_model="qwen2.5vl:3b",
                    routing_log=log,
                ),
            )
        )
    raise ValueError(f"unknown_provider:{provider}")


def run_hybrid_extraction(path: Path) -> UnifiedDocumentRepresentation:
    started = time.perf_counter()
    log: list[str] = ["hybrid:start"]
    providers: list[str] = []
    text = ""
    fields: dict = {}
    lines: list = []
    routed_ocr = False
    routed_mm = False
    init_ms: float | None = None

    suffix = path.suffix.lower()
    is_scan = suffix in {".png", ".jpg", ".jpeg", ".webp"}
    profile: dict = {"has_usable_text": False}

    if suffix == ".pdf":
        text, fields, lines, _, profile = extract_with_pdfplumber(path)
        providers.append("pdfplumber")
        log.append("route:pdf_native_text_probe")
        if profile.get("has_usable_text"):
            log.append("route:deterministic_pdf")
        else:
            log.append("route:low_text_escalate_ocr")
    elif is_scan:
        log.append("route:scan_image_ocr")
    else:
        log.append("route:unsupported_format")

    if (suffix == ".pdf" and not profile.get("has_usable_text")) or is_scan:
        ocr_text, ocr_fields, ocr_lines, ocr_ms, ocr_name, ocr_log = extract_text_with_ocr(path)
        log.extend(ocr_log)
        routed_ocr = True
        if ocr_text.strip():
            text = ocr_text
            fields = merge_field_maps(fields, ocr_fields)
            if len(ocr_lines) >= len(lines):
                lines = ocr_lines
            providers.append(ocr_name)
            profile["has_usable_text"] = len(text.strip()) >= 20
            log.append(f"route:ocr_provider={ocr_name}")
        else:
            log.append("route:ocr_failed")

    if is_scan and len(text.strip()) < 20:
        try:
            mm_type, mm_fields, mm_lines, mm_latency = extract_structured_with_ollama(path)
            providers.append("ollama_vision")
            routed_mm = True
            fields = merge_field_maps(fields, mm_fields)
            if mm_lines:
                lines = mm_lines
            doc_type, cls_conf = mm_type, 0.55 if mm_type != DocumentType.AMBIGUOUS else 0.35
            log.append("route:scan_structured_multimodal")
        except Exception as exc:  # noqa: BLE001
            log.append(f"route:scan_multimodal_error:{exc!r}")
            doc_type, cls_conf = classify_document(text)
    else:
        doc_type, cls_conf = classify_document(text)
    fields = _apply_text_verification(fields, text)

    missing = [
        name
        for name in CriticalFields
        if not fields.get(name) or not (fields[name].raw or fields[name].normalized)
    ]
    need_mm = bool(missing) and not routed_mm and (routed_ocr or is_scan or not profile.get("has_usable_text"))
    if need_mm and is_scan and "tesseract" in providers and len(text.strip()) >= 80 and len(lines) >= 1:
        # Strong OCR pass: abstain from vision rather than overwrite with unverified values.
        missing = [
            name
            for name in missing
            if not fields.get(name) or not (fields[name].raw or fields[name].normalized)
        ]
        need_mm = False
    if need_mm:
        try:
            mm_fields, mm_latency = extract_with_ollama(path, missing_fields=missing[:5])
            providers.append("ollama_vision")
            fields = merge_field_maps(fields, mm_fields)
            routed_mm = True
            log.append(f"route:multimodal_fill fields={missing[:5]}")
        except Exception as exc:  # noqa: BLE001
            log.append(f"route:multimodal_error:{exc!r}")

    method = "hybrid"
    if providers == ["pdfplumber"]:
        method = "deterministic"
    elif len(providers) == 1 and providers[0] != "pdfplumber":
        method = providers[0]

    fin_provider = providers[-1] if providers else "financial_recovery"
    fin_meta: dict = {"actions": [], "rollup_explanation": None}
    if os.environ.get("PRISM_FINANCIAL_RECOVERY", "1") != "0":
        fields, lines, fin_meta = recover_money_fields(fields, lines, text, provider=fin_provider)
    rep = UnifiedDocumentRepresentation(
        document_type=doc_type,
        classification_confidence=cls_conf,
        fields=fields,
        line_items=lines,
        currency=_currency_from_fields(fields),
        processing=ProcessingMetadata(
            providers_used=providers or ["none"],
            primary_method=method,
            latency_ms=(time.perf_counter() - started) * 1000,
            init_ms=init_ms,
            peak_rss_mb=_peak_rss_mb(),
            routed_to_ocr=routed_ocr,
            routed_to_multimodal=routed_mm,
            scan_source=is_scan or (routed_ocr and suffix in {".png", ".jpg", ".jpeg", ".webp"}),
            ollama_model="qwen2.5vl:3b" if routed_mm else None,
            routing_log=log,
            financial_recovery_actions=list(fin_meta.get("actions") or []),
            rollup_explanation=fin_meta.get("rollup_explanation"),
        ),
    )
    if not text and doc_type == DocumentType.UNKNOWN:
        rep.needs_review = True
    return validate_representation(rep)