"""Reconcile Phase 7 automation metrics with exact cohorts and definitions."""

from __future__ import annotations

import json
import sys
from collections import defaultdict
from dataclasses import asdict, dataclass
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from experiments.benchmark_eval import entity_matching_block, load_production_matcher, readiness_outcome
from prism_intelligence.matching.evaluation import wilson_ci
from prism_intelligence.pipeline import run_hybrid_extraction

SUITE = ROOT / "benchmarks" / "suite"
MANIFEST = json.loads((SUITE / "manifest.json").read_text(encoding="utf-8"))
FROZEN = json.loads((ROOT / "experiments" / "phase5d_frozen_config.json").read_text(encoding="utf-8"))
OUT = ROOT / "experiments" / "output" / "phase7_metrics_reconciliation.json"

_TOL = Decimal("0.05")


@dataclass
class Counts:
    n: int = 0
    auto: int = 0
    incorrect_auto: int = 0
    unnecessary_manual: int = 0
    correct_manual: int = 0

    @property
    def automation_rate(self) -> float | None:
        return round(self.auto / self.n, 4) if self.n else None


def _gt_financially_valid(entry: dict) -> bool:
    if "financial_discrepancy" in (entry.get("flags") or []):
        return False
    gt = entry["ground_truth"]
    if gt.get("document_type") != "invoice":
        return False
    try:
        st, tx, tot = Decimal(gt["subtotal"]), Decimal(gt["tax"]), Decimal(gt["total"])
        return abs(st + tx - tot) <= _TOL
    except Exception:  # noqa: BLE001
        return False


def _gt_financially_invalid(entry: dict) -> bool:
    if gt := entry.get("ground_truth"):
        if gt.get("document_type") != "invoice":
            return False
    if "financial_discrepancy" in (entry.get("flags") or []):
        return True
    gt = entry["ground_truth"]
    try:
        st, tx, tot = Decimal(gt["subtotal"]), Decimal(gt["tax"]), Decimal(gt["total"])
        return abs(st + tx - tot) > _TOL
    except Exception:  # noqa: BLE001
        return False


def main() -> None:
    cal = FROZEN.get("calibration", {})
    cohort = [d for d in MANIFEST["documents"] if d["split"] in {"development", "calibration"}]
    matcher = load_production_matcher(frozen=FROZEN)
    rows: list[dict] = []

    all_docs = Counts()
    all_invoices = Counts()
    valid_invoices = Counts()
    invalid_invoices = Counts()
    eligible_invoices = Counts()
    eligible_valid = Counts()
    digital_valid = Counts()
    scan_valid = Counts()

    for entry in cohort:
        rep = run_hybrid_extraction(SUITE / entry["path"])
        pred = rep.to_review_payload(extraction_version=1)
        pred["entity_matching"] = entity_matching_block(pred, matcher)
        row = readiness_outcome(
            entry,
            entry["ground_truth"],
            pred,
            matcher,
            min_conf=float(cal.get("min_critical_field_confidence", 0.75)),
            min_entity=float(cal.get("min_entity_auto_confidence", 0.92)),
            require_line_entity_matches=bool(cal.get("require_line_entity_matches_for_auto_ready", False)),
            require_reconciliation=bool(cal.get("requires_reconciliation_for_auto_ready", False)),
        )
        bucket = row["bucket"]
        truth = entry["ground_truth"]
        is_invoice = truth.get("document_type") == "invoice"
        gt_valid = _gt_financially_valid(entry)
        gt_invalid = _gt_financially_invalid(entry)
        op_eligible = bool(row["operationally_eligible"])
        crit_ok = bool(row["crit_ok"])

        def bump(c: Counts) -> None:
            c.n += 1
            if bucket == "correct_auto_ready":
                c.auto += 1
            elif bucket == "incorrect_auto_ready":
                c.incorrect_auto += 1
            elif bucket == "unnecessary_manual_review":
                c.unnecessary_manual += 1
            else:
                c.correct_manual += 1

        bump(all_docs)
        if is_invoice:
            bump(all_invoices)
            if gt_valid:
                bump(valid_invoices)
            if gt_invalid:
                bump(invalid_invoices)
            if op_eligible:
                bump(eligible_invoices)
            if op_eligible and gt_valid:
                bump(eligible_valid)
            if gt_valid and entry.get("format") == "digital_pdf":
                bump(digital_valid)
            if gt_valid and entry.get("format") == "synthetic_scan_png":
                bump(scan_valid)

        rows.append(
            {
                "path": entry["path"],
                "format": entry.get("format"),
                "bucket": bucket,
                "crit_ok": crit_ok,
                "operationally_eligible": op_eligible,
                "gt_invoice": is_invoice,
                "gt_financially_valid": gt_valid,
                "gt_financially_invalid": gt_invalid,
                "flags": entry.get("flags") or [],
                "readiness_reasons": row["readiness_reasons"],
            }
        )

    invalid_rejected = invalid_invoices.correct_manual + invalid_invoices.unnecessary_manual
    invalid_auto = invalid_invoices.incorrect_auto

    payload = {
        "cohort": "development+calibration",
        "n_documents": len(cohort),
        "definitions": {
            "overall_automation": "bucket=correct_auto_ready / all documents in cohort",
            "eligible_invoice": "predicted invoice + HybridMatcher supplier confident auto_matched (no GT)",
            "gt_financially_valid_invoice": "invoice without financial_discrepancy flag and |subtotal+tax-total|<=0.05",
            "gt_financially_invalid_invoice": "financial_discrepancy flag OR totals inconsistent",
            "unnecessary_manual_review": "not auto-ready AND critical fields match GT (eval diagnostic)",
            "valid_invoice_automation": "correct_auto_ready among GT-valid invoices only",
            "invalid_detection": "not incorrect_auto_ready among GT-invalid (should block)",
        },
        "metrics": {
            "overall_automation": {
                "numerator": all_docs.auto,
                "denominator": all_docs.n,
                "rate": all_docs.automation_rate,
                "wilson_95ci": wilson_ci(all_docs.auto, all_docs.n),
            },
            "eligible_invoice_automation": {
                "numerator": eligible_invoices.auto,
                "denominator": eligible_invoices.n,
                "rate": eligible_invoices.automation_rate,
                "wilson_95ci": wilson_ci(eligible_invoices.auto, eligible_invoices.n),
            },
            "consistent_eligible_invoice_automation": {
                "numerator": eligible_valid.auto,
                "denominator": eligible_valid.n,
                "rate": eligible_valid.automation_rate,
                "wilson_95ci": wilson_ci(eligible_valid.auto, eligible_valid.n),
            },
            "valid_invoice_automation_all_eligible_suppliers": {
                "numerator": valid_invoices.auto,
                "denominator": valid_invoices.n,
                "rate": valid_invoices.automation_rate,
                "wilson_95ci": wilson_ci(valid_invoices.auto, valid_invoices.n),
            },
            "digital_pdf_gt_valid_invoice_automation": {
                "numerator": digital_valid.auto,
                "denominator": digital_valid.n,
                "rate": digital_valid.automation_rate,
                "wilson_95ci": wilson_ci(digital_valid.auto, digital_valid.n),
            },
            "scan_gt_valid_invoice_automation": {
                "numerator": scan_valid.auto,
                "denominator": scan_valid.n,
                "rate": scan_valid.automation_rate,
                "wilson_95ci": wilson_ci(scan_valid.auto, scan_valid.n),
            },
        },
        "diagnostics": {
            "incorrect_automatic_readiness": all_docs.incorrect_auto,
            "unnecessary_manual_review_total": all_docs.unnecessary_manual,
            "unnecessary_on_gt_valid_invoices": sum(
                1 for r in rows if r["bucket"] == "unnecessary_manual_review" and r["gt_financially_valid"]
            ),
            "unnecessary_on_gt_invalid_invoices": sum(
                1 for r in rows if r["bucket"] == "unnecessary_manual_review" and r["gt_financially_invalid"]
            ),
            "invalid_invoices_blocked_correctly": {
                "numerator": invalid_rejected,
                "denominator": invalid_invoices.n,
                "incorrect_auto": invalid_auto,
            },
        },
        "bucket_counts": {
            "all_documents": asdict(all_docs),
            "all_invoices": asdict(all_invoices),
            "gt_valid_invoices": asdict(valid_invoices),
            "gt_invalid_invoices": asdict(invalid_invoices),
            "operationally_eligible": asdict(eligible_invoices),
            "eligible_and_gt_valid": asdict(eligible_valid),
        },
        "per_document_path": "experiments/output/phase7_metrics_reconciliation_rows.jsonl",
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    Path(payload["per_document_path"]).write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    print(json.dumps(payload["metrics"], indent=2))
    print(json.dumps(payload["diagnostics"], indent=2))


if __name__ == "__main__":
    main()