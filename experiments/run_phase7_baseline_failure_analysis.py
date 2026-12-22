"""Reproduce Phase 5D readiness baseline and categorize non-auto-ready documents."""

from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from experiments.benchmark_eval import critical_fields_correct, load_production_matcher, readiness_outcome
from experiments.phase7_failure_categories import categorize_reason, primary_category
from prism_intelligence.pipeline import run_hybrid_extraction

SUITE = ROOT / "benchmarks" / "suite"
MANIFEST = SUITE / "manifest.json"
FROZEN = ROOT / "experiments" / "phase5d_frozen_config.json"
PUBLISHED = ROOT / "experiments" / "output" / "phase5d_readiness_evaluation.json"
OUT = ROOT / "experiments" / "output" / "phase7_baseline_failure_analysis.json"
PER_DOC = ROOT / "experiments" / "output" / "phase7_readiness_per_doc.jsonl"


def _counterfactual_gain(rows: list[dict]) -> dict[str, dict[str, float]]:
    """If a category were fully remediated among unnecessary+correct-field rows, coverage lift."""
    n = len(rows)
    auto = sum(1 for r in rows if r["bucket"] == "correct_auto_ready")
    lifts: dict[str, dict[str, float]] = {}
    fixable = [r for r in rows if r["bucket"] == "unnecessary_manual_review" and r["crit_ok"]]
    for cat in (
        "extraction_quality",
        "ocr_errors",
        "confidence_or_source",
        "entity_matching",
        "financial_validation",
        "reconciliation",
        "unnecessary_abstention",
        "other",
    ):
        count = sum(1 for r in fixable if r["primary_category"] == cat)
        lifts[cat] = {
            "unnecessary_eligible_fixable_docs": count,
            "delta_automation_coverage_all": round(count / n, 4) if n else 0.0,
            "share_of_unnecessary_manual_review": round(count / max(1, len(fixable)), 4),
        }
    lifts["_baseline"] = {
        "n_documents": n,
        "correct_auto_ready": auto,
        "automation_coverage_all": round(auto / n, 4) if n else 0.0,
        "unnecessary_manual_review": sum(1 for r in rows if r["bucket"] == "unnecessary_manual_review"),
        "correct_manual_review": sum(1 for r in rows if r["bucket"] == "correct_manual_review"),
    }
    return lifts


def main() -> None:
    frozen = json.loads(FROZEN.read_text(encoding="utf-8"))
    cal = frozen.get("calibration", {})
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    cohort = [d for d in manifest["documents"] if d["split"] in {"development", "calibration"}]
    matcher = load_production_matcher(frozen=frozen)
    buckets = Counter()
    category_counts: Counter[str] = Counter()
    reason_counts: Counter[str] = Counter()
    per_doc: list[dict] = []

    PER_DOC.parent.mkdir(parents=True, exist_ok=True)
    with PER_DOC.open("w", encoding="utf-8") as sink:
        for entry in cohort:
            pred = run_hybrid_extraction(SUITE / entry["path"]).to_review_payload(extraction_version=1)
            truth = entry["ground_truth"]
            row = readiness_outcome(
                entry,
                truth,
                pred,
                matcher,
                min_conf=float(cal.get("min_critical_field_confidence", 0.75)),
                min_entity=float(cal.get("min_entity_auto_confidence", 0.92)),
                require_line_entity_matches=bool(
                    cal.get("require_line_entity_matches_for_auto_ready", False)
                ),
                require_reconciliation=bool(cal.get("requires_reconciliation_for_auto_ready", False)),
            )
            buckets[row["bucket"]] += 1
            crit_ok = bool(row["crit_ok"])
            reasons = row["readiness_reasons"]
            for r in reasons:
                reason_counts[r.split(":")[0] if ":" in r else r] += 1
            primary = primary_category(reasons) if row["bucket"] != "correct_auto_ready" else "auto_ready"
            if row["bucket"] != "correct_auto_ready":
                category_counts[primary] += 1
            doc_row = {
                "path": row["path"],
                "split": entry.get("split"),
                "format": entry.get("format"),
                "document_type_truth": truth.get("document_type"),
                "bucket": row["bucket"],
                "crit_ok": crit_ok,
                "operationally_eligible": row["operationally_eligible"],
                "readiness_reasons": reasons,
                "reason_categories": [categorize_reason(r) for r in reasons],
                "primary_category": primary,
            }
            per_doc.append(doc_row)
            sink.write(json.dumps(doc_row) + "\n")

    n = len(cohort) or 1
    op_eligible = sum(1 for r in per_doc if r["operationally_eligible"])
    op_auto = sum(
        1 for r in per_doc if r["operationally_eligible"] and r["bucket"] == "correct_auto_ready"
    )
    reproduced = {
        "n_documents": len(cohort),
        "buckets": dict(buckets),
        "automation_coverage_all": round(buckets["correct_auto_ready"] / n, 4),
        "incorrect_automatic_readiness": buckets["incorrect_auto_ready"],
        "operationally_eligible_invoices": op_eligible,
        "automation_coverage_eligible": round(op_auto / op_eligible, 4) if op_eligible else None,
    }
    published = json.loads(PUBLISHED.read_text(encoding="utf-8")) if PUBLISHED.is_file() else {}
    baseline_match = {
        k: reproduced.get(k) == published.get(k)
        for k in (
            "n_documents",
            "automation_coverage_all",
            "incorrect_automatic_readiness",
            "operationally_eligible_invoices",
            "automation_coverage_eligible",
        )
    }

    non_auto = [r for r in per_doc if r["bucket"] != "correct_auto_ready"]
    invoice_non_auto = [r for r in non_auto if r.get("document_type_truth") == "invoice"]

    payload = {
        "cohort": "development+calibration",
        "frozen_config": str(FROZEN.relative_to(ROOT)),
        "baseline_reproduced": reproduced,
        "published_phase5d_readiness": {k: published.get(k) for k in baseline_match},
        "baseline_matches_published": baseline_match,
        "non_automatic_readiness": {
            "total": len(non_auto),
            "invoices": len(invoice_non_auto),
            "by_bucket": dict(Counter(r["bucket"] for r in non_auto)),
            "primary_category_counts": dict(category_counts),
            "reason_prefix_counts": dict(reason_counts.most_common(40)),
        },
        "counterfactual_coverage_if_category_fully_remediated": _counterfactual_gain(per_doc),
        "per_doc_path": str(PER_DOC.relative_to(ROOT)),
        "note": "Counterfactuals apply only to unnecessary_manual_review with correct critical fields.",
    }
    OUT.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(json.dumps(payload, indent=2))


if __name__ == "__main__":
    main()