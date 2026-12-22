"""Re-measure the published Phase 5D and reconciliation claims with whichever code is on PYTHONPATH.

Usage: python experiments/remeasure_published_claims.py <label> <output.json>
Writes only <output.json>; the original Phase 3B/5D artifacts are left untouched.
"""

from __future__ import annotations

import json
import sys
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from experiments.benchmark_eval import load_production_matcher, readiness_outcome
from experiments.run_phase3b_reconciliation_benchmark import MANIFEST as RECON_MANIFEST
from experiments.run_phase3b_reconciliation_benchmark import load_context
from prism_intelligence.evaluation import aggregate_scores, score_document
from prism_intelligence.matching.evaluation import wilson_ci
from prism_intelligence.pipeline import run_hybrid_extraction
from prism_intelligence.reconciliation.engine import ThreeWayReconciliationEngine


def _rate(numerator: int, denominator: int) -> dict:
    return {
        "numerator": numerator,
        "denominator": denominator,
        "rate": round(numerator / denominator, 4) if denominator else None,
        "wilson_95ci": wilson_ci(numerator, denominator) if denominator else None,
    }


def _invalid_invoice(entry: dict) -> bool:
    truth = entry["ground_truth"]
    if truth.get("document_type") != "invoice":
        return False
    gap = Decimal(truth["subtotal"]) + Decimal(truth["tax"]) - Decimal(truth["total"])
    return "financial_discrepancy" in (entry.get("flags") or []) or abs(gap) > Decimal("0.05")


def _readiness() -> dict:
    frozen = json.loads((ROOT / "experiments" / "phase5d_frozen_config.json").read_text(encoding="utf-8"))
    cal = frozen["calibration"]
    suite = ROOT / "benchmarks" / "suite"
    documents = json.loads((suite / "manifest.json").read_text(encoding="utf-8"))["documents"]
    cohort = [d for d in documents if d["split"] in {"development", "calibration"}]
    matcher = load_production_matcher(frozen=frozen)
    auto = eligible = eligible_auto = header_wrong = lines_wrong = invalid = incorrect = 0
    for entry in cohort:
        pred = run_hybrid_extraction(suite / entry["path"]).to_review_payload(extraction_version=1)
        truth = entry["ground_truth"]
        row = readiness_outcome(
            entry, truth, pred, matcher,
            min_conf=float(cal["min_critical_field_confidence"]),
            min_entity=float(cal["min_entity_auto_confidence"]),
            require_line_entity_matches=bool(cal["require_line_entity_matches_for_auto_ready"]),
            require_reconciliation=bool(cal["requires_reconciliation_for_auto_ready"]),
        )
        ready = not row["readiness_reasons"]
        eligible += row["operationally_eligible"]
        if not ready:
            continue
        auto += 1
        eligible_auto += row["operationally_eligible"]
        score = score_document(doc_id=entry["id"], pred=pred, truth=truth, failed=False, latency_ms=0)
        wrong_header = not row["crit_ok"]
        wrong_lines = bool(score.line_cell.fp or score.line_cell.fn)
        bad_transaction = _invalid_invoice(entry)
        header_wrong += wrong_header
        lines_wrong += wrong_lines
        invalid += bad_transaction
        incorrect += wrong_header or wrong_lines or bad_transaction
    return {
        "documents": len(cohort),
        "automation_all": _rate(auto, len(cohort)),
        "automation_eligible_invoices": _rate(eligible_auto, eligible),
        "incorrect_auto_ready_header_fields_only": header_wrong,
        "incorrect_auto_ready_strict": _rate(incorrect, auto),
        "strict_components": {"header_wrong": header_wrong, "lines_wrong": lines_wrong, "invalid_invoice": invalid},
    }


def _extraction() -> dict:
    suite = ROOT / "benchmarks" / "phase5d_final"
    documents = json.loads((suite / "manifest.json").read_text(encoding="utf-8"))["documents"]
    scores: dict[str, list] = {}
    for entry in documents:
        pred = run_hybrid_extraction(suite / entry["path"]).to_review_payload(extraction_version=1)
        scores.setdefault(entry["format"], []).append(
            score_document(doc_id=entry["id"], pred=pred, truth=entry["ground_truth"], failed=False, latency_ms=0)
        )
    out = {}
    for name, rows in [*scores.items(), ("all", [s for group in scores.values() for s in group])]:
        agg = aggregate_scores(rows)
        out[name] = {k: agg[k] for k in ("documents", "critical_field_f1", "line_cell_f1")}
    return out


def _reconciliation() -> dict:
    cases = [c for c in json.loads(RECON_MANIFEST.read_text(encoding="utf-8"))["cases"]
             if c["split"] in {"development", "calibration", "held_out"}]
    engine = ThreeWayReconciliationEngine()
    out = {}
    for split in ("dev_and_calibration", "held_out"):
        chosen = [c for c in cases if (c["split"] == "held_out") == (split == "held_out")]
        matched = false_pass = 0
        for case in chosen:
            outcome = engine.reconcile(load_context(case)).outcome.value
            matched += outcome == case["expect_outcome"]
            false_pass += outcome == "passed" and case["expect_outcome"] != "passed"
        out[split] = {"decision_accuracy": _rate(matched, len(chosen)), "false_passes": false_pass}
    return out


def main() -> None:
    label, target = sys.argv[1], Path(sys.argv[2])
    result = {
        "label": label,
        "readiness_phase5d": _readiness(),
        "extraction_phase5d_final": _extraction(),
        "reconciliation_phase3b": _reconciliation(),
    }
    target.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
