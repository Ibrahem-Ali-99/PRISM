"""Root-cause taxonomy for 59 unnecessary_manual_review documents."""

from __future__ import annotations

import json
import sys
from collections import Counter
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from prism_intelligence.pipeline import run_hybrid_extraction

SUITE = ROOT / "benchmarks" / "suite"
MANIFEST = json.loads((SUITE / "manifest.json").read_text(encoding="utf-8"))
BY_PATH = {d["path"]: d for d in MANIFEST["documents"]}
PER_DOC = ROOT / "experiments" / "output" / "phase7_readiness_per_doc.jsonl"
OUT = ROOT / "experiments" / "output" / "phase7_unnecessary_manual_root_causes.json"

_TOL = Decimal("0.05")


def _truth_consistent(gt: dict) -> bool:
    try:
        st, tx, tot = Decimal(gt["subtotal"]), Decimal(gt["tax"]), Decimal(gt["total"])
        return abs(st + tx - tot) <= _TOL
    except Exception:  # noqa: BLE001
        return False


def _classify(meta: dict, entry: dict, pred: dict, rep) -> dict:
    gt = entry["ground_truth"]
    flags = entry.get("flags") or []
    causes: list[str] = []
    if "financial_discrepancy" in flags:
        causes.append("benchmark_intentional_financial_discrepancy")
    if not _truth_consistent(gt):
        causes.append("ground_truth_internally_inconsistent")
    ve = list(rep.validation_errors or [])
    if any(e == "scan_default_review_required" or "scan_default" in meta.get("readiness_reasons", [""])[0] for e in []):
        pass
    if any("scan_default_review_required" in r for r in meta.get("readiness_reasons", [])):
        causes.append("scan_default_review_policy")
    for code in ve:
        if code.startswith("line_internal_inconsistent"):
            causes.append("line_item_qty_unit_total_mismatch")
        elif code == "financial_totals_inconsistent":
            causes.append("incorrect_or_conflicting_header_money_fields")
        elif code.startswith("line_items_vs_subtotal_mismatch"):
            causes.append("line_rollup_vs_subtotal" + (":advisory" if ":" in code else ":blocking"))
        elif code.startswith("line_items_plus_tax"):
            causes.append("line_rollup_plus_tax_vs_total" + (":advisory" if ":" in code else ":blocking"))
    fields = pred.get("fields") or {}
    for key in ("subtotal", "tax", "total"):
        f = fields.get(key) or {}
        if (f.get("value") or f.get("normalized")) and not ((f.get("source") or {}).get("text_excerpt")):
            causes.append(f"incomplete_source_evidence:{key}")
    if not causes:
        causes.append("other")
    return {
        "path": meta["path"],
        "format": entry.get("format"),
        "document_type": gt.get("document_type"),
        "operationally_eligible": meta.get("operationally_eligible"),
        "flags": flags,
        "ground_truth_financially_consistent": _truth_consistent(gt),
        "validation_errors": ve,
        "recovery_actions": list(rep.processing.financial_recovery_actions or []),
        "rollup_explanation": rep.processing.rollup_explanation,
        "causes": list(dict.fromkeys(causes)),
        "primary_cause": causes[0],
        "note": "crit_ok vs GT does not imply financially valid — see financial_discrepancy flags.",
    }


def main() -> None:
    rows = []
    for line in PER_DOC.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        meta = json.loads(line)
        if meta.get("bucket") != "unnecessary_manual_review":
            continue
        entry = BY_PATH[meta["path"]]
        rep = run_hybrid_extraction(SUITE / entry["path"])
        pred = rep.to_review_payload(extraction_version=1)
        rows.append(_classify(meta, entry, pred, rep))
    primary = Counter(r["primary_cause"] for r in rows)
    all_c = Counter()
    for r in rows:
        for c in r["causes"]:
            all_c[c] += 1
    fixable = [r for r in rows if r["ground_truth_financially_consistent"] and "benchmark_intentional" not in r["primary_cause"]]
    payload = {
        "n_unnecessary_manual": len(rows),
        "primary_cause_counts": dict(primary.most_common()),
        "all_cause_counts": dict(all_c.most_common()),
        "financially_consistent_truth_subset": len(fixable),
        "documents": rows,
    }
    OUT.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(json.dumps({k: payload[k] for k in payload if k != "documents"}, indent=2))


if __name__ == "__main__":
    main()