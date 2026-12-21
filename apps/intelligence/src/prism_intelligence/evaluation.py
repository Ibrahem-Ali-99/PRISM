"""Benchmark evaluation with correct FN/FP handling (no free credit for missing GT fields)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Any

CRITICAL_BY_TYPE: dict[str, list[str]] = {
    "invoice": ["vendor", "invoice_number", "document_date", "subtotal", "tax", "total"],
    "purchase_order": ["vendor", "document_number", "document_date", "subtotal", "tax", "total"],
    "goods_receipt": ["vendor", "document_number", "document_date", "total"],
}

CELL_KEYS = ["sku", "qty", "unit_price", "line_total"]


def normalize_scalar(key: str, value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    if key in {"subtotal", "tax", "total", "unit_price", "line_total"} or key.endswith("_price"):
        try:
            return str(Decimal(text.replace(",", "").replace("$", "")).quantize(Decimal("0.01")))
        except InvalidOperation:
            return text.lower()
    if key in {"qty", "quantity"}:
        try:
            return str(Decimal(text).quantize(Decimal("0.01")))
        except InvalidOperation:
            return text
    if key == "document_date":
        m = re.search(r"(\d{4})-(\d{2})-(\d{2})", text)
        if m:
            return f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
    return re.sub(r"\s+", " ", text).lower()


def _pred_field(payload: dict[str, Any], key: str) -> str | None:
    fields = payload.get("fields") or {}
    if key == "invoice_number":
        for k in ("invoice_number", "document_number"):
            fv = fields.get(k) or {}
            val = fv.get("normalized") or fv.get("value") or fv.get("raw")
            n = normalize_scalar(key, val)
            if n:
                return n
        return None
    if key == "document_number":
        for k in ("document_number", "invoice_number", "po_reference", "po_number", "grn_number"):
            fv = fields.get(k) or {}
            val = fv.get("normalized") or fv.get("value") or fv.get("raw")
            n = normalize_scalar(key, val)
            if n:
                return n
        return None
    fv = fields.get(key) or {}
    val = fv.get("normalized") or fv.get("value") or fv.get("raw")
    return normalize_scalar(key, val)


def _truth_field(truth: dict[str, Any], key: str) -> str | None:
    if key == "invoice_number":
        return normalize_scalar(key, truth.get("invoice_number") or truth.get("document_number"))
    if key == "document_number":
        return normalize_scalar(key, truth.get("document_number") or truth.get("po_reference"))
    return normalize_scalar(key, truth.get(key))


def values_match(key: str, pred: str | None, truth: str | None) -> bool:
    if truth is None:
        return False
    if pred is None:
        return False
    if key in {"subtotal", "tax", "total", "unit_price", "line_total"}:
        try:
            return abs(Decimal(pred) - Decimal(truth)) <= Decimal("0.05")
        except InvalidOperation:
            return pred == truth
    return truth in pred or pred in truth or pred == truth


@dataclass
class FieldScores:
    tp: int = 0
    fp: int = 0
    fn: int = 0
    skipped_gt: int = 0

    @property
    def precision(self) -> float:
        if self.tp + self.fp == 0:
            return 0.0
        return self.tp / (self.tp + self.fp)

    @property
    def recall(self) -> float:
        if self.tp + self.fn == 0:
            return 0.0
        return self.tp / (self.tp + self.fn)

    @property
    def f1(self) -> float:
        p, r = self.precision, self.recall
        return (2 * p * r / (p + r)) if (p + r) else 0.0


@dataclass
class DocumentScore:
    document_id: str
    failed: bool
    classification_ok: bool
    critical: FieldScores = field(default_factory=FieldScores)
    line_cell: FieldScores = field(default_factory=FieldScores)
    line_rows_truth: int = 0
    line_rows_complete: int = 0
    latency_ms: float = 0.0
    pred_type: str | None = None
    truth_type: str | None = None
    routing_notes: list[str] = field(default_factory=list)


def score_document(
    *,
    doc_id: str,
    pred: dict[str, Any],
    truth: dict[str, Any],
    failed: bool,
    latency_ms: float,
) -> DocumentScore:
    truth_type = truth.get("document_type")
    pred_type = pred.get("document_type")
    ds = DocumentScore(
        document_id=doc_id,
        failed=failed,
        classification_ok=bool(truth_type and pred_type and pred_type == truth_type),
        latency_ms=latency_ms,
        pred_type=pred_type,
        truth_type=truth_type,
    )
    proc = pred.get("processing") or {}
    if isinstance(proc, dict):
        ds.routing_notes = list(proc.get("routing_log") or [])

    keys = CRITICAL_BY_TYPE.get(truth_type or "", ["vendor", "document_number", "total"])
    if failed:
        for key in keys:
            tval = _truth_field(truth, key)
            if tval is None:
                ds.critical.skipped_gt += 1
            else:
                ds.critical.fn += 1
        for trow in truth.get("line_items") or []:
            for ck in CELL_KEYS:
                if normalize_scalar(ck, trow.get("qty" if ck == "qty" else ck)):
                    ds.line_cell.fn += 1
        return ds

    for key in keys:
        tval = _truth_field(truth, key)
        if key == "po_reference" and tval is None:
            ds.critical.skipped_gt += 1
            continue
        if tval is None and key not in {"subtotal", "tax"}:
            ds.critical.skipped_gt += 1
            continue
        pval = _pred_field(pred, key)
        if pval and not tval:
            ds.critical.fp += 1
        elif not pval and tval:
            ds.critical.fn += 1
        elif values_match(key, pval, tval):
            ds.critical.tp += 1
        else:
            ds.critical.fp += 1
            ds.critical.fn += 1

    truth_rows = truth.get("line_items") or []
    pred_rows = pred.get("line_items") or []
    ds.line_rows_truth = len(truth_rows)

    def row_cells(row: dict) -> dict[str, str | None]:
        return {
            "sku": normalize_scalar("sku", row.get("sku") or row.get("description")),
            "qty": normalize_scalar("qty", row.get("qty") or row.get("quantity")),
            "unit_price": normalize_scalar("unit_price", row.get("unit_price")),
            "line_total": normalize_scalar("line_total", row.get("line_total")),
        }

    used_pred: set[int] = set()
    for trow in truth_rows:
        tcells = row_cells(trow)
        best_idx = None
        best_hits = -1
        for i, prow in enumerate(pred_rows):
            if i in used_pred:
                continue
            pcells = row_cells(prow)
            hits = sum(1 for ck in CELL_KEYS if values_match(ck, pcells.get(ck), tcells.get(ck)) and tcells.get(ck))
            if hits > best_hits:
                best_hits = hits
                best_idx = i
        complete = True
        if best_idx is None:
            ds.line_cell.fn += sum(1 for ck in CELL_KEYS if tcells.get(ck))
            continue
        used_pred.add(best_idx)
        pcells = row_cells(pred_rows[best_idx])
        row_ok = True
        for ck in CELL_KEYS:
            tv, pv = tcells.get(ck), pcells.get(ck)
            if tv is None:
                continue
            if values_match(ck, pv, tv):
                ds.line_cell.tp += 1
            else:
                ds.line_cell.fp += 1
                ds.line_cell.fn += 1
                row_ok = False
        if row_ok:
            ds.line_rows_complete += 1

    for i, prow in enumerate(pred_rows):
        if i not in used_pred:
            pcells = row_cells(prow)
            ds.line_cell.fp += sum(1 for ck in CELL_KEYS if pcells.get(ck))

    return ds


def aggregate_scores(rows: list[DocumentScore]) -> dict[str, Any]:
    crit = FieldScores()
    cells = FieldScores()
    for r in rows:
        crit.tp += r.critical.tp
        crit.fp += r.critical.fp
        crit.fn += r.critical.fn
        cells.tp += r.line_cell.tp
        cells.fp += r.line_cell.fp
        cells.fn += r.line_cell.fn
    n = len(rows) or 1
    row_complete = sum(r.line_rows_complete for r in rows)
    row_truth = sum(r.line_rows_truth for r in rows)
    return {
        "documents": len(rows),
        "failure_rate": round(sum(1 for r in rows if r.failed) / n, 4),
        "classification_accuracy": round(sum(1 for r in rows if r.classification_ok) / n, 4),
        "critical_field_precision": round(crit.precision, 4),
        "critical_field_recall": round(crit.recall, 4),
        "critical_field_f1": round(crit.f1, 4),
        "line_cell_precision": round(cells.precision, 4),
        "line_cell_recall": round(cells.recall, 4),
        "line_cell_f1": round(cells.f1, 4),
        "line_row_complete_accuracy": round(row_complete / max(row_truth, 1), 4),
        "mean_latency_ms": round(sum(r.latency_ms for r in rows) / n, 2),
    }