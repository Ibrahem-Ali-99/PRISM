"""Per-document financial root cause for unnecessary_manual_review cohort."""

from __future__ import annotations

import json
import sys
from collections import Counter
from decimal import Decimal, InvalidOperation
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from prism_intelligence.pipeline import run_hybrid_extraction

SUITE = ROOT / "benchmarks" / "suite"
MANIFEST = SUITE / "manifest.json"
PER_DOC = ROOT / "experiments" / "output" / "phase7_readiness_per_doc.jsonl"
OUT = ROOT / "experiments" / "output" / "phase7_unnecessary_manual_root_causes.json"

TWO = Decimal("0.01")


def _dec(v) -> Decimal | None:
    if v is None:
        return None
    try:
        return Decimal(str(v).replace(",", "").replace("$", "")).quantize(TWO)
    except (InvalidOperation, ValueError):
        return None


def _field_val(fields: dict, key: str) -> Decimal | None:
    raw = fields.get(key) or {}
    if isinstance(raw, dict):
        return _dec(raw.get("normalized") or raw.get("value") or raw.get("raw"))
    return _dec(raw)


def classify_financial(
    truth: dict,
    pred: dict,
    *,
    path: str,
) -> dict:
    fields = pred.get("fields") or {}
    lines = pred.get("line_items") or []
    t_sub, t_tax, t_tot = _dec(truth.get("subtotal")), _dec(truth.get("tax")), _dec(truth.get("total"))
    p_sub, p_tax, p_tot = _field_val(fields, "subtotal"), _field_val(fields, "tax"), _field_val(fields, "total")
    line_sum = Decimal("0")
    for row in lines:
        q, u = row.get("qty") or row.get("quantity"), row.get("unit_price")
        lt = row.get("line_total")
        if q is not None and u is not None:
            line_sum += Decimal(str(q)) * Decimal(str(u))
        elif lt is not None:
            line_sum += Decimal(str(lt))
    line_sum = line_sum.quantize(TWO)
    t_lines = truth.get("line_items") or []
    causes: list[str] = []
    if p_tot is not None and t_tot is not None and p_tot == t_tot:
        if p_sub is not None and t_sub is not None and p_sub != t_sub:
            causes.append("incorrect_monetary_extraction:subtotal")
        if p_tax is not None and t_tax is not None and p_tax != t_tax:
            causes.append("incorrect_monetary_extraction:tax")
        if p_sub is None:
            causes.append("missing_monetary_field:subtotal")
        if p_tax is None:
            causes.append("missing_monetary_field:tax")
    elif p_tot is not None and t_tot is not None and p_tot != t_tot:
        causes.append("incorrect_monetary_extraction:total")
    if len(lines) < len(t_lines):
        causes.append("missing_line_items")
    elif len(lines) > len(t_lines):
        causes.append("duplicated_or_extra_line_items")
    if lines and t_sub is not None:
        if abs(line_sum - (p_sub or Decimal(0))) > Decimal("0.15"):
            if p_sub is not None and abs(line_sum - t_sub) <= Decimal("0.15"):
                causes.append("incorrect_subtotal_footer_vs_line_sum")
            else:
                causes.append("line_items_vs_subtotal")
    if p_sub is not None and p_tax is not None and p_tot is not None:
        if abs((p_sub + p_tax) - p_tot) > Decimal("0.05"):
            causes.append("header_financial_totals_inconsistent")
    if p_sub is not None and p_tax is not None and p_tot is not None and lines:
        if abs((line_sum + p_tax) - p_tot) > Decimal("2.50"):
            causes.append("line_rollup_plus_tax_vs_total")
    # Source evidence
    weak_src = []
    for key in ("subtotal", "tax", "total"):
        f = fields.get(key) or {}
        if isinstance(f, dict) and (f.get("value") or f.get("normalized")):
            src = f.get("source") or {}
            if not (isinstance(src, dict) and src.get("text_excerpt")):
                weak_src.append(key)
    if weak_src:
        causes.append(f"incomplete_source_evidence:{','.join(weak_src)}")
    if not causes:
        causes.append("validation_assumption_or_scan_policy")
    primary = causes[0]
    return {
        "path": path,
        "pred": {"subtotal": str(p_sub), "tax": str(p_tax), "total": str(p_tot), "line_count": len(lines)},
        "truth": {"subtotal": str(t_sub), "tax": str(t_tax), "total": str(t_tot), "line_count": len(t_lines)},
        "line_sum": str(line_sum),
        "causes": causes,
        "primary_cause": primary,
        "validation_errors": list(pred.get("validation_errors") or []),
        "readiness_reasons": pred.get("_readiness_reasons", []),
    }


def main() -> None:
    manifest = {d["path"]: d for d in json.loads(MANIFEST.read_text(encoding="utf-8"))["documents"]}
    rows = []
    if not PER_DOC.is_file():
        raise SystemExit(f"Missing {PER_DOC}")
    for line in PER_DOC.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        meta = json.loads(line)
        if meta.get("bucket") != "unnecessary_manual_review":
            continue
        entry = manifest[meta["path"]]
        rep = run_hybrid_extraction(SUITE / entry["path"])
        pred = rep.to_review_payload(extraction_version=1)
        pred["validation_errors"] = rep.validation_errors
        rows.append(classify_financial(entry["ground_truth"], pred, path=meta["path"]))
    counts = Counter(r["primary_cause"] for r in rows)
    cause_flat = Counter()
    for r in rows:
        for c in r["causes"]:
            cause_flat[c] += 1
    payload = {
        "n_unnecessary_manual": len(rows),
        "primary_cause_counts": dict(counts.most_common()),
        "all_cause_counts": dict(cause_flat.most_common()),
        "documents": rows,
    }
    OUT.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(json.dumps({k: payload[k] for k in ("n_unnecessary_manual", "primary_cause_counts", "all_cause_counts")}, indent=2))


if __name__ == "__main__":
    main()