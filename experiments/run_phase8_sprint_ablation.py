"""Quantify recovery from sprint fixes on the 16 previously failed valid digital PDFs."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from experiments.benchmark_eval import load_production_matcher, readiness_outcome
from experiments.phase8_production_reconcile import (
    entity_matching_with_ids,
    reconciliation_block_to_payload,
    run_production_reconciliation,
)
from prism_intelligence.evaluation import aggregate_scores, score_document
from prism_intelligence.pipeline import run_hybrid_extraction

FROZEN = json.loads((ROOT / "experiments" / "phase8_final_frozen_config.json").read_text(encoding="utf-8"))
PROC = json.loads((ROOT / "benchmarks" / "phase8_independent" / "procurement_fixtures.json").read_text())[
    "by_po_reference"
]
OUT = ROOT / "experiments" / "output" / "phase8_sprint_ablation.json"

FAILED_PATHS = [
    f"final_independent/p8_layout_{fam:02d}/invoice_{fam:02d}_04.pdf"
    for fam in (3, 4, 8, 9, 13, 14, 18, 19, 23, 24, 28, 29, 33, 34, 38, 39)
]


def _eval_paths(paths: list[str], *, tab_norm: bool) -> dict:
    os.environ["PRISM_PDFPLUMBER_TAB_NORM"] = "1" if tab_norm else "0"
    os.environ.setdefault("PRISM_FINANCIAL_RECOVERY", "1")
    os.environ.setdefault("PRISM_TABLE_EXTRACT", "1")
    matcher = load_production_matcher(frozen=FROZEN)
    manifest = {d["path"]: d for d in json.loads((ROOT / "benchmarks" / "phase8_independent" / "manifest.json").read_text())["documents"]}
    auto = 0
    scores = []
    for rel in paths:
        entry = manifest[rel]
        rep = run_hybrid_extraction(ROOT / "benchmarks" / "phase8_independent" / rel)
        pred = rep.to_review_payload(extraction_version=1)
        pred["entity_matching"] = entity_matching_with_ids(pred, matcher)
        pred["reconciliation"] = reconciliation_block_to_payload(
            run_production_reconciliation(pred, procurement_by_po=PROC)
        )
        row = readiness_outcome(
            entry,
            entry["ground_truth"],
            pred,
            matcher,
            min_conf=0.75,
            min_entity=0.92,
            require_line_entity_matches=False,
            require_reconciliation=True,
        )
        if row["bucket"] == "correct_auto_ready":
            auto += 1
        scores.append(
            score_document(
                doc_id=entry["id"],
                pred=pred,
                truth=entry["ground_truth"],
                failed=False,
                latency_ms=1.0,
            )
        )
    agg = aggregate_scores(scores)
    return {
        "auto_ready": auto,
        "denominator": len(paths),
        "critical_field_f1": agg.get("critical_field_f1"),
        "line_cell_f1": agg.get("line_cell_f1"),
    }


def main() -> None:
    before = _eval_paths(FAILED_PATHS, tab_norm=False)
    after = _eval_paths(FAILED_PATHS, tab_norm=True)
    payload = {
        "cohort": "16 valid digital tab-layout invoices (doc_idx=4)",
        "before_pdfplumber_tab_normalize": before,
        "after_pdfplumber_tab_normalize": after,
        "invoices_recovered": after["auto_ready"] - before["auto_ready"],
    }
    OUT.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(json.dumps(payload, indent=2))


if __name__ == "__main__":
    main()