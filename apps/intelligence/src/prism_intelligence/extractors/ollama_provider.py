from __future__ import annotations

import base64
import json
import re
import time
from io import BytesIO
from pathlib import Path
from typing import Any

import httpx
from PIL import Image

from prism_intelligence.representation import (
    ConfidenceBasis,
    DocumentType,
    FieldValue,
    LineItem,
    SourceRef,
)

DEFAULT_MODEL = "qwen2.5vl:3b"
DEFAULT_HOST = "http://127.0.0.1:11434"
MAX_IMAGE_PX = 1024
REQUEST_TIMEOUT = 180.0

_JSON_BLOCK = re.compile(r"\{[\s\S]*\}")
_ALLOWED_TYPES = {"invoice", "purchase_order", "goods_receipt"}


def _prepare_image_bytes(path: Path) -> bytes:
    suffix = path.suffix.lower()
    if suffix in {".png", ".jpg", ".jpeg", ".webp"}:
        img = Image.open(path).convert("RGB")
        img.thumbnail((MAX_IMAGE_PX, MAX_IMAGE_PX))
        buf = BytesIO()
        img.save(buf, format="PNG")
        return buf.getvalue()
    if suffix == ".pdf":
        import pdfplumber

        with pdfplumber.open(path) as pdf:
            page = pdf.pages[0]
            pil = page.to_image(resolution=150).original
            pil.thumbnail((MAX_IMAGE_PX, MAX_IMAGE_PX))
            buf = BytesIO()
            pil.save(buf, format="PNG")
            return buf.getvalue()
    return path.read_bytes()


def _parse_json_response(raw_text: str) -> dict[str, Any]:
    text = raw_text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z]*\s*", "", text)
        text = text.replace("```", "").strip()
    match = _JSON_BLOCK.search(text)
    if not match:
        return {}
    try:
        return json.loads(match.group(0))
    except json.JSONDecodeError:
        return {}


def extract_with_ollama(
    path: Path,
    *,
    missing_fields: list[str],
    host: str = DEFAULT_HOST,
    model: str = DEFAULT_MODEL,
) -> tuple[dict[str, FieldValue], float]:
    if not missing_fields:
        return {}, 0.0
    structured, latency = _call_ollama(path, missing_fields=missing_fields, host=host, model=model)
    return structured.get("fields") or {}, latency


def extract_structured_with_ollama(
    path: Path,
    *,
    host: str = DEFAULT_HOST,
    model: str = DEFAULT_MODEL,
) -> tuple[DocumentType, dict[str, FieldValue], list[LineItem], float]:
    fields_keys = [
        "vendor",
        "invoice_number",
        "document_number",
        "po_reference",
        "document_date",
        "currency",
        "subtotal",
        "tax",
        "total",
    ]
    structured, latency = _call_ollama(path, missing_fields=fields_keys, full_schema=True, host=host, model=model)
    doc_type_raw = structured.get("document_type")
    doc_type = DocumentType.AMBIGUOUS
    if isinstance(doc_type_raw, str) and doc_type_raw in _ALLOWED_TYPES:
        doc_type = DocumentType(doc_type_raw)
    return doc_type, structured.get("fields") or {}, structured.get("line_items") or [], latency


def _call_ollama(
    path: Path,
    *,
    missing_fields: list[str],
    full_schema: bool = False,
    host: str = DEFAULT_HOST,
    model: str = DEFAULT_MODEL,
) -> tuple[dict[str, Any], float]:
    started = time.perf_counter()
    image_b64 = base64.b64encode(_prepare_image_bytes(path)).decode("ascii")
    schema_hint = (
        '{"document_type":"invoice|purchase_order|goods_receipt|null",'
        '"vendor":null,"invoice_number":null,"document_number":null,"po_reference":null,'
        '"document_date":null,"currency":null,"subtotal":null,"tax":null,"total":null,'
        '"line_items":[{"sku":null,"qty":null,"unit_price":null,"line_total":null}]}'
        if full_schema
        else "{" + ",".join(f'"{k}":null' for k in missing_fields) + "}"
    )
    prompt = (
        "Extract structured data from this business document image. "
        f"Return JSON only matching: {schema_hint}. "
        "Use null when not visible. Never guess."
    )
    payload = {"model": model, "prompt": prompt, "images": [image_b64], "stream": False}
    out: dict[str, Any] = {"fields": {}, "line_items": []}
    try:
        response = httpx.post(f"{host}/api/generate", json=payload, timeout=REQUEST_TIMEOUT)
        body = response.json()
        data = _parse_json_response(body.get("response") or "")
        if full_schema:
            dt = data.get("document_type")
            out["document_type"] = dt if dt in _ALLOWED_TYPES else None
            out["line_items"] = _map_line_items(data.get("line_items") or [])
        keys = _ALL_FIELD_KEYS if full_schema else missing_fields
        out["fields"] = _map_fields(data, keys)
    except Exception as exc:  # noqa: BLE001
        out["error"] = repr(exc)
    return out, (time.perf_counter() - started) * 1000


_ALL_FIELD_KEYS = [
    "vendor",
    "invoice_number",
    "document_number",
    "po_reference",
    "document_date",
    "currency",
    "subtotal",
    "tax",
    "total",
]


def _map_fields(data: dict[str, Any], keys: list[str]) -> dict[str, FieldValue]:
    mapped: dict[str, FieldValue] = {}
    for key in keys:
        val = data.get(key)
        if val is None or str(val).strip() == "":
            mapped[key] = FieldValue(confidence=0.0, confidence_basis=ConfidenceBasis.MISSING)
        else:
            from prism_intelligence.normalize import normalize_date, normalize_money

            normalized = str(val)
            if key in {"subtotal", "tax", "total"}:
                normalized = normalize_money(str(val)) or normalized
            if key == "document_date":
                normalized = normalize_date(str(val)) or normalized
            mapped[key] = FieldValue(
                raw=str(val),
                normalized=normalized,
                confidence=0.45,
                confidence_basis=ConfidenceBasis.LLM_UNVERIFIED,
                source=SourceRef(provider="ollama_vision", text_excerpt=str(val)[:80]),
            )
    return mapped


def _map_line_items(rows: list[Any]) -> list[LineItem]:
    items: list[LineItem] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        items.append(
            LineItem(
                sku=str(row.get("sku") or "") or None,
                quantity=float(row["qty"]) if row.get("qty") is not None else None,
                unit_price=float(row["unit_price"]) if row.get("unit_price") is not None else None,
                line_total=float(row["line_total"]) if row.get("line_total") is not None else None,
                confidence=0.4,
                confidence_basis=ConfidenceBasis.LLM_UNVERIFIED,
                source=SourceRef(provider="ollama_vision"),
            )
        )
    return items