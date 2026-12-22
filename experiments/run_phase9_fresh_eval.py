"""Single-pass frozen evaluation. Every reported metric is derived from one per-document ledger.

Usage: python experiments/run_phase9_fresh_eval.py <cohort> [--post-fix[=label]]

--post-fix re-scores changed code on already seen cohorts: a regression check, not an independent result.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

os.environ["PRISM_FINANCIAL_RECOVERY"] = "1"
os.environ["PRISM_TABLE_EXTRACT"] = "1"

from experiments.benchmark_eval import load_production_matcher, readiness_outcome
from experiments.phase8_production_reconcile import (
    entity_matching_with_ids,
    reconciliation_block_to_payload,
    run_production_reconciliation,
)
from prism_intelligence.evaluation import score_document
from prism_intelligence.matching.evaluation import wilson_ci
from prism_intelligence.pipeline import run_hybrid_extraction

CONFIG = ROOT / "experiments" / "prism_optimized_production_frozen.json"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _invalid_reasons(entry: dict) -> list[str]:
    """Ground-truth invalidity: labelled defects, or header arithmetic that does not add up."""
    defects = {"financial_discrepancy", "total_overstated", "quantity_not_received", "unit_price_above_po"}
    reasons = sorted(defects & set(entry.get("flags") or []))
    gt = entry["ground_truth"]
    if abs(Decimal(gt["subtotal"]) + Decimal(gt["tax"]) - Decimal(gt["total"])) > Decimal("0.05"):
        reasons.append("header_arithmetic")
    return reasons


def _rate(numerator: int, denominator: int) -> dict:
    return {
        "numerator": numerator,
        "denominator": denominator,
        "rate": round(numerator / denominator, 4) if denominator else None,
        "wilson_95ci": wilson_ci(numerator, denominator) if denominator else None,
    }


def _prf(rows: list[dict], key: str) -> dict:
    tp = sum(r[key]["tp"] for r in rows)
    fp = sum(r[key]["fp"] for r in rows)
    fn = sum(r[key]["fn"] for r in rows)
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {"tp": tp, "fp": fp, "fn": fn, "precision": round(precision, 4), "recall": round(recall, 4),
            "f1": round(f1, 4)}


def _summarise(rows: list[dict]) -> dict:
    digital = [r for r in rows if r["format"] == "digital_pdf"]
    scans = [r for r in rows if r["format"] != "digital_pdf"]
    valid = [r for r in rows if not r["invalid_reasons"] and r["supported"]]
    invalid = [r for r in rows if r["invalid_reasons"]]
    valid_digital = [r for r in digital if not r["invalid_reasons"] and r["supported"]]
    auto = [r for r in rows if r["auto_ready"]]
    latencies = sorted(r["latency_ms"] for r in rows)
    return {
        "documents": len(rows),
        "digital_pdf": {"documents": len(digital), "critical_fields": _prf(digital, "critical"),
                        "line_cells": _prf(digital, "line_cell")},
        "scan_png": {"documents": len(scans), "critical_fields": _prf(scans, "critical"),
                     "line_cells": _prf(scans, "line_cell")},
        "automation_valid_digital": _rate(sum(r["auto_ready"] for r in valid_digital), len(valid_digital)),
        "automation_valid_all_formats": _rate(sum(r["auto_ready"] for r in valid), len(valid)),
        "automation_overall": _rate(len(auto), len(rows)),
        "manual_review_overall": _rate(len(rows) - len(auto), len(rows)),
        "manual_review_digital": _rate(sum(not r["auto_ready"] for r in digital), len(digital)),
        "manual_review_scan": _rate(sum(not r["auto_ready"] for r in scans), len(scans)),
        # Strict: auto-ready while the transaction is invalid, or any critical field or line cell is wrong.
        "incorrect_automatic_readiness": _rate(
            sum(bool(r["invalid_reasons"]) or not r["supported"] or r["critical"]["fp"] + r["critical"]["fn"]
                + r["line_cell"]["fp"] + r["line_cell"]["fn"] > 0 for r in auto),
            len(auto),
        ),
        "invalid_invoices_held_for_review": _rate(sum(not r["auto_ready"] for r in invalid), len(invalid)),
        "reconciliation_critical_false_pass": _rate(
            sum(r["reconciliation_passed"] for r in invalid), len(invalid)
        ),
        "latency_ms": {
            "mean": round(sum(latencies) / len(latencies), 1),
            "p50": round(latencies[len(latencies) // 2], 1),
            "p95": round(latencies[min(len(latencies) - 1, int(len(latencies) * 0.95))], 1),
            "scope": "in-process extraction, matching and reconciliation; excludes queue, database and ERP",
        },
    }


def main() -> None:
    cohort = sys.argv[1]
    suite = ROOT / "benchmarks" / cohort
    flag = next((arg for arg in sys.argv[2:] if arg.startswith("--post-fix")), None)
    post_fix = flag is not None
    label = flag.partition("=")[2] if flag else ""
    name = "_".join(filter(None, [cohort, "post_fix" if post_fix else "", label]))
    ledger_path = ROOT / "experiments" / "output" / f"{name}_ledger.jsonl"
    out_path = ROOT / "experiments" / "output" / f"{name}_evaluation.json"
    if out_path.exists():
        raise SystemExit(f"{out_path.name} exists: the frozen evaluation runs once.")
    if not post_fix:
        subprocess.run([sys.executable, str(ROOT / "experiments" / "phase9_freeze.py"), "--check"], check=True)

    frozen = json.loads(CONFIG.read_text(encoding="utf-8"))
    cal = frozen["calibration"]
    manifest = json.loads((suite / "manifest.json").read_text(encoding="utf-8"))
    procurement = json.loads((suite / "procurement_fixtures.json").read_text(encoding="utf-8"))["by_po_reference"]
    catalog_rel = (suite / "matching_manifest.json").relative_to(ROOT).as_posix()
    matcher = load_production_matcher(
        frozen={"entity_matching": {"manifest_path": catalog_rel, "enable_semantic": False}}
    )

    rows: list[dict] = []
    for entry in manifest["documents"]:
        start = time.perf_counter()
        error = None
        pred: dict = {}
        recon: dict = {}
        bucket_row: dict = {"readiness_reasons": ["processing_error"], "operationally_eligible": False}
        try:
            rep = run_hybrid_extraction(suite / entry["path"])
            pred = rep.to_review_payload(extraction_version=1)
            pred["validation_errors"] = list(rep.validation_errors or [])
            pred["processing"] = rep.processing.model_dump()
            pred["entity_matching"] = entity_matching_with_ids(pred, matcher)
            recon = run_production_reconciliation(pred, procurement_by_po=procurement)
            pred["reconciliation"] = reconciliation_block_to_payload(recon)
            bucket_row = readiness_outcome(
                entry, entry["ground_truth"], pred, matcher,
                min_conf=float(cal["min_critical_field_confidence"]),
                min_entity=float(cal["min_entity_auto_confidence"]),
                require_line_entity_matches=bool(cal["require_line_entity_matches_for_auto_ready"]),
                require_reconciliation=True,
            )
        except Exception as exc:  # noqa: BLE001 - a crash is a recorded failure, not a skipped document
            error = f"{type(exc).__name__}: {exc}"
        latency = (time.perf_counter() - start) * 1000
        score = score_document(doc_id=entry["id"], pred=pred, truth=entry["ground_truth"],
                               failed=error is not None, latency_ms=latency)
        reasons = bucket_row["readiness_reasons"]
        rows.append({
            "id": entry["id"], "path": entry["path"], "format": entry["format"],
            "invalid_reasons": _invalid_reasons(entry),
            # Three-way matching needs a PO; invoices without one are outside the automatable scope.
            "supported": bool(entry["ground_truth"].get("po_reference")),
            "eligible": bool(bucket_row["operationally_eligible"]),
            "auto_ready": error is None and not reasons,
            "readiness_reasons": reasons,
            "reconciliation_passed": recon.get("outcome") in {"passed", "warning"}
            and recon.get("critical_exception_count", 0) == 0,
            "critical": {"tp": score.critical.tp, "fp": score.critical.fp, "fn": score.critical.fn},
            "line_cell": {"tp": score.line_cell.tp, "fp": score.line_cell.fp, "fn": score.line_cell.fn},
            "latency_ms": round(latency, 1),
            "error": error,
        })

    ledger_path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    result = {
        "cohort": cohort,
        "independent": not post_fix,
        "evaluated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "hashes": {
            "freeze_record": _sha256(ROOT / "experiments" / "phase9_freeze_record.json"),
            "config": _sha256(CONFIG),
            "manifest": _sha256(suite / "manifest.json"),
            "catalog": _sha256(suite / "matching_manifest.json"),
            "procurement": _sha256(suite / "procurement_fixtures.json"),
            "ledger": _sha256(ledger_path),
        },
        "policy": {"requires_reconciliation_for_auto_ready": True, "scan_default_review_required": True},
        "errors": sum(1 for r in rows if r["error"]),
        **_summarise(rows),
    }
    out_path.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
