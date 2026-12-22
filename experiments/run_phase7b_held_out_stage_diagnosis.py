"""Stage-by-stage diagnosis for phase7_entity_eval sealed held-out invoices."""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from experiments.benchmark_eval import entity_matching_block, load_production_matcher, readiness_outcome
from experiments.phase7b_pipeline_stages import diagnose_stages
from prism_intelligence.pipeline import run_hybrid_extraction

FROZEN = json.loads((ROOT / "experiments" / "phase7_frozen_config.json").read_text(encoding="utf-8"))
CAL = FROZEN.get("calibration", {})
DOC_MANIFEST = json.loads((ROOT / "benchmarks" / "phase7_entity_eval" / "document_manifest.json").read_text(encoding="utf-8"))
SUITE_MANIFEST = json.loads((ROOT / "benchmarks" / "suite" / "manifest.json").read_text(encoding="utf-8"))
SEALED_MANIFEST = json.loads((ROOT / "benchmarks" / "phase7_sealed" / "manifest.json").read_text(encoding="utf-8"))
BY_SUITE = {d["path"]: d for d in SUITE_MANIFEST["documents"]}
BY_D7 = {d["path"]: d for d in SEALED_MANIFEST["documents"]}
MATCH = json.loads((ROOT / "benchmarks" / "phase7_entity_eval" / "matching_manifest.json").read_text(encoding="utf-8"))
OUT = ROOT / "experiments" / "output" / "phase7b_held_out_stage_diagnosis.json"
EVAL_ROOT = ROOT / "benchmarks" / "phase7_entity_eval"


def _resolve_entry(doc: dict) -> tuple[Path, dict]:
    rel = doc["path"]
    path = (EVAL_ROOT / rel).resolve()
    if doc["source"] == "suite":
        key = rel.replace("../suite/", "")
        return path, BY_SUITE[key]
    key = rel.replace("../phase7_sealed/", "")
    return path, BY_D7[key]


def main() -> None:
    matcher = load_production_matcher(frozen=FROZEN)
    sealed = [d for d in DOC_MANIFEST["documents"] if d["split"] == "sealed"]
    invoices = []
    first_stage = Counter()
    catalog_vendors = {s["name"] for s in MATCH["catalog"]["suppliers"]}

    for doc in sealed:
        path, entry = _resolve_entry(doc)
        truth = entry["ground_truth"]
        if truth.get("document_type") != "invoice":
            continue
        rep = run_hybrid_extraction(path)
        pred = rep.to_review_payload(extraction_version=1)
        pred["validation_errors"] = list(rep.validation_errors or [])
        pred["processing"] = rep.processing.model_dump()
        pred["entity_matching"] = entity_matching_block(pred, matcher)
        diag = diagnose_stages(
            pred,
            min_critical_confidence=float(CAL.get("min_critical_field_confidence", 0.75)),
            min_entity_auto_confidence=float(CAL.get("min_entity_auto_confidence", 0.92)),
            require_line_entity_matches=bool(CAL.get("require_line_entity_matches_for_auto_ready", False)),
            require_reconciliation=bool(CAL.get("requires_reconciliation_for_auto_ready", False)),
        )
        row = readiness_outcome(
            entry,
            truth,
            pred,
            matcher,
            min_conf=float(CAL.get("min_critical_field_confidence", 0.75)),
            min_entity=float(CAL.get("min_entity_auto_confidence", 0.92)),
            require_line_entity_matches=bool(CAL.get("require_line_entity_matches_for_auto_ready", False)),
            require_reconciliation=bool(CAL.get("requires_reconciliation_for_auto_ready", False)),
        )
        vendor_gt = truth.get("vendor")
        invoices.append(
            {
                "path": doc["path"],
                "format": entry.get("format"),
                "layout_family": entry.get("layout_family"),
                "gt_vendor": vendor_gt,
                "vendor_in_eval_catalog": vendor_gt in catalog_vendors,
                "pred_vendor": (pred.get("fields") or {}).get("vendor", {}).get("value"),
                "bucket": row["bucket"],
                "first_blocking_stage": diag["first_blocking_stage"],
                "stages": diag["stages"],
                "supplier_matching": pred["entity_matching"].get("supplier"),
            }
        )
        first_stage[diag["first_blocking_stage"] or "none_auto_ready"] += 1

    env_check = {
        "catalog_suppliers": len(MATCH["catalog"]["suppliers"]),
        "catalog_products": len(MATCH["catalog"]["products"]),
        "tenant_po_grn_seeded_in_eval": False,
        "reconciliation_runs_in_eval": False,
        "matcher_manifest": FROZEN.get("entity_matching", {}).get("manifest_path"),
        "note": "Sealed eval uses HybridMatcher catalog JSON only — no API tenant PO/GRN/reconciliation DB.",
    }

    payload = {
        "partition": "phase7_entity_eval/sealed/invoices_only",
        "n_invoices": len(invoices),
        "first_blocking_stage_counts": dict(first_stage.most_common()),
        "evaluation_environment": env_check,
        "documents": invoices,
    }
    OUT.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(json.dumps({k: payload[k] for k in ("n_invoices", "first_blocking_stage_counts", "evaluation_environment")}, indent=2))


if __name__ == "__main__":
    main()