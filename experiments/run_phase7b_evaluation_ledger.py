"""Single document-level ledger; all Phase 7 aggregate metrics derive from here."""

from __future__ import annotations

import json
import os
import sys
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from experiments.benchmark_eval import entity_matching_block, load_production_matcher, readiness_outcome
from prism_intelligence.matching.evaluation import wilson_ci
from prism_intelligence.pipeline import run_hybrid_extraction

SUITE = ROOT / "benchmarks" / "suite"
EVAL_ROOT = ROOT / "benchmarks" / "phase7_entity_eval"
FROZEN = json.loads((ROOT / "experiments" / "phase7_frozen_config.json").read_text(encoding="utf-8"))
CAL = FROZEN.get("calibration", {})
OUT_LEDGER = ROOT / "experiments" / "output" / "phase7b_evaluation_ledger.jsonl"
OUT_METRICS = ROOT / "experiments" / "output" / "phase7b_evaluation_metrics.json"
_TOL = Decimal("0.05")


def _gt_valid_invoice(entry: dict) -> bool:
    flags = entry.get("flags") or []
    if "financial_discrepancy" in flags or "financial_discrepancy_advisory" in flags:
        return False
    gt = entry["ground_truth"]
    if gt.get("document_type") != "invoice":
        return False
    try:
        st, tx, tot = Decimal(gt["subtotal"]), Decimal(gt["tax"]), Decimal(gt["total"])
        return abs(st + tx - tot) <= _TOL
    except Exception:  # noqa: BLE001
        return False


def _gt_invalid_invoice(entry: dict) -> bool:
    return entry["ground_truth"].get("document_type") == "invoice" and not _gt_valid_invoice(entry)


def _assert_invariants(rows: list[dict], *, cohort_label: str) -> list[str]:
    errors: list[str] = []
    for r in rows:
        if r["cohort"] != cohort_label:
            continue
        if r["eligible_valid"] and not r["eligible"]:
            errors.append(f"eligible_valid without eligible: {r['path']}")
        if r["eligible"] and r["pred_document_type"] != "invoice":
            errors.append(f"eligible but pred not invoice: {r['path']}")
        if r["eligible_valid"] and not r["gt_valid_invoice"]:
            errors.append(f"eligible_valid but gt invalid: {r['path']}")
        if r["unnecessary_manual"] and not r["crit_ok"]:
            errors.append(f"unnecessary_manual but not crit_ok: {r['path']}")
        if r["incorrect_auto_ready"]:
            errors.append(f"incorrect_auto_ready: {r['path']}")
    subset = [r for r in rows if r["cohort"] == cohort_label]
    n_eligible = sum(1 for r in subset if r["eligible"])
    n_ev = sum(1 for r in subset if r["eligible_valid"])
    if n_ev > n_eligible:
        errors.append(f"{cohort_label}: eligible_valid {n_ev} > eligible {n_eligible}")
    n_gt_valid = sum(1 for r in subset if r["gt_valid_invoice"])
    if n_ev > n_gt_valid:
        errors.append(f"{cohort_label}: eligible_valid {n_ev} > gt_valid_invoice {n_gt_valid}")
    return errors


def _load_cohort() -> list[tuple[str, Path, dict, str]]:
    suite_manifest = json.loads((SUITE / "manifest.json").read_text(encoding="utf-8"))
    sealed_manifest = json.loads((ROOT / "benchmarks" / "phase7_sealed" / "manifest.json").read_text(encoding="utf-8"))
    by_suite = {d["path"]: d for d in suite_manifest["documents"]}
    by_sealed = {d["path"]: d for d in sealed_manifest["documents"]}
    doc_manifest = json.loads((EVAL_ROOT / "document_manifest.json").read_text(encoding="utf-8"))

    items: list[tuple[str, Path, dict, str]] = []
    for entry in suite_manifest["documents"]:
        if entry["split"] not in {"development", "calibration"}:
            continue
        items.append(("dev_cal", SUITE / entry["path"], entry, entry["split"]))

    for doc in doc_manifest["documents"]:
        if doc["split"] != "sealed":
            continue
        rel = doc["path"]
        path = (EVAL_ROOT / rel).resolve()
        if doc["source"] == "suite":
            entry = by_suite[rel.replace("../suite/", "")]
        else:
            entry = by_sealed[rel.replace("../phase7_sealed/", "")]
        items.append(("sealed_independent", path, entry, "sealed"))
    return items


def _evaluate_row(
    *,
    cohort: str,
    split: str,
    path: Path,
    entry: dict,
    matcher,
) -> dict:
    rep = run_hybrid_extraction(path)
    pred = rep.to_review_payload(extraction_version=1)
    pred["entity_matching"] = entity_matching_block(pred, matcher)
    row = readiness_outcome(
        entry,
        entry["ground_truth"],
        pred,
        matcher,
        min_conf=float(CAL.get("min_critical_field_confidence", 0.75)),
        min_entity=float(CAL.get("min_entity_auto_confidence", 0.92)),
        require_line_entity_matches=bool(CAL.get("require_line_entity_matches_for_auto_ready", False)),
        require_reconciliation=bool(CAL.get("requires_reconciliation_for_auto_ready", False)),
    )
    gt = entry["ground_truth"]
    auto = row["bucket"] == "correct_auto_ready"
    incorrect = row["bucket"] == "incorrect_auto_ready"
    return {
        "cohort": cohort,
        "path": str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path),
        "split": split,
        "format": entry.get("format"),
        "gt_document_type": gt.get("document_type"),
        "pred_document_type": pred.get("document_type"),
        "gt_valid_invoice": _gt_valid_invoice(entry),
        "gt_invalid_invoice": _gt_invalid_invoice(entry),
        "eligible": bool(row["operationally_eligible"]),
        "eligible_valid": bool(row["operationally_eligible"]) and _gt_valid_invoice(entry),
        "bucket": row["bucket"],
        "auto_ready": auto,
        "incorrect_auto_ready": incorrect,
        "crit_ok": bool(row["crit_ok"]),
        "unnecessary_manual": row["bucket"] == "unnecessary_manual_review",
        "correct_reject_invalid": _gt_invalid_invoice(entry) and not auto,
        "readiness_reasons": row["readiness_reasons"],
    }


def main() -> None:
    os.environ.setdefault("PRISM_FINANCIAL_RECOVERY", "1")
    os.environ.setdefault("PRISM_TABLE_EXTRACT", "1")
    matcher = load_production_matcher(frozen=FROZEN)
    rows: list[dict] = []
    for cohort, path, entry, split in _load_cohort():
        rows.append(_evaluate_row(cohort=cohort, split=split, path=path, entry=entry, matcher=matcher))

    invariant_errors: list[str] = []
    for label in ("dev_cal", "sealed_independent"):
        invariant_errors.extend(_assert_invariants(rows, cohort_label=label))

    OUT_LEDGER.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")

    def _rate(cohort: str, pred) -> dict:
        subset = [r for r in rows if r["cohort"] == cohort and pred(r)]
        n = len(subset)
        auto = sum(1 for r in subset if r["auto_ready"])
        return {
            "numerator": auto,
            "denominator": n,
            "rate": round(auto / n, 4) if n else None,
            "wilson_95ci": wilson_ci(auto, n) if n else None,
        }

    def _block(cohort: str) -> dict:
        return {
            "overall_automation": _rate(cohort, lambda r: True),
            "eligible_invoice_automation": _rate(cohort, lambda r: r["eligible"]),
            "eligible_gt_valid_automation": _rate(cohort, lambda r: r["eligible_valid"]),
            "gt_valid_invoice_automation": _rate(cohort, lambda r: r["gt_valid_invoice"]),
            "digital_pdf_gt_valid": _rate(
                cohort, lambda r: r["gt_valid_invoice"] and r["format"] == "digital_pdf"
            ),
            "scan_gt_valid": _rate(
                cohort, lambda r: r["gt_valid_invoice"] and r["format"] == "synthetic_scan_png"
            ),
            "invalid_invoice_detection": {
                "denominator": sum(1 for r in rows if r["cohort"] == cohort and r["gt_invalid_invoice"]),
                "correctly_not_auto": sum(
                    1 for r in rows if r["cohort"] == cohort and r["gt_invalid_invoice"] and not r["auto_ready"]
                ),
                "incorrect_auto": sum(
                    1 for r in rows if r["cohort"] == cohort and r["gt_invalid_invoice"] and r["auto_ready"]
                ),
            },
            "unnecessary_manual_review": {
                "total": sum(1 for r in rows if r["cohort"] == cohort and r["unnecessary_manual"]),
                "on_gt_valid": sum(
                    1 for r in rows if r["cohort"] == cohort and r["unnecessary_manual"] and r["gt_valid_invoice"]
                ),
                "on_gt_invalid": sum(
                    1 for r in rows if r["cohort"] == cohort and r["unnecessary_manual"] and r["gt_invalid_invoice"]
                ),
            },
            "incorrect_auto_ready_count": sum(
                1 for r in rows if r["cohort"] == cohort and r["incorrect_auto_ready"]
            ),
        }

    metrics = {
        "frozen_config": "experiments/phase7_frozen_config.json",
        "ledger": str(OUT_LEDGER.relative_to(ROOT)),
        "invariant_errors": invariant_errors,
        "cohorts": {
            "development_calibration": _block("dev_cal"),
            "sealed_independent": _block("sealed_independent"),
        },
        "reconciled_67_97_note": "eligible_gt_valid uses operationally_eligible AND gt_valid_invoice; denominator 97 is eligible invoices in dev_cal.",
    }
    OUT_METRICS.write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()