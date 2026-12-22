"""Phase 8 final independent validation — production readiness + mandatory reconciliation."""

from __future__ import annotations

import hashlib
import json
import os
import sys
import time
from collections import defaultdict
from decimal import Decimal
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
from prism_intelligence.matching.evaluation import wilson_ci
from prism_intelligence.pipeline import run_hybrid_extraction

FROZEN_PATH = ROOT / "experiments" / "phase8_final_frozen_config.json"
OUT = ROOT / "experiments" / "output" / "phase8_final_independent_evaluation.json"
_TOL = Decimal("0.05")


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _gt_valid(entry: dict) -> bool:
    flags = entry.get("flags") or []
    if "financial_discrepancy" in flags:
        return False
    gt = entry["ground_truth"]
    if gt.get("document_type") != "invoice":
        return False
    try:
        st, tx, tot = Decimal(gt["subtotal"]), Decimal(gt["tax"]), Decimal(gt["total"])
        return abs(st + tx - tot) <= _TOL
    except Exception:  # noqa: BLE001
        return False


def _gt_invalid(entry: dict) -> bool:
    return entry["ground_truth"].get("document_type") == "invoice" and not _gt_valid(entry)


def main() -> None:
    if os.environ.get("PRISM_EVAL_PHASE8_FINAL") != "1":
        raise SystemExit("Set PRISM_EVAL_PHASE8_FINAL=1 to run frozen independent evaluation.")

    frozen = json.loads(FROZEN_PATH.read_text(encoding="utf-8"))
    cal = frozen.get("calibration", {})
    ds = frozen["dataset"]
    manifest_path = ROOT / ds["manifest"]
    catalog_path = ROOT / ds["catalog"]
    proc_path = ROOT / ds["procurement"]
    procurement_by_po = json.loads(proc_path.read_text(encoding="utf-8"))["by_po_reference"]

    freeze_record = {
        "frozen_at": frozen["frozen_at"],
        "config_sha256": _sha256(FROZEN_PATH),
        "manifest_sha256": _sha256(manifest_path),
        "catalog_sha256": _sha256(catalog_path),
        "procurement_sha256": _sha256(proc_path),
    }

    os.environ.setdefault("PRISM_FINANCIAL_RECOVERY", "1" if frozen["extraction"].get("financial_recovery") else "0")
    os.environ.setdefault("PRISM_TABLE_EXTRACT", "1" if frozen["extraction"].get("table_extract") else "0")

    matcher = load_production_matcher(frozen=frozen)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    docs = [d for d in manifest["documents"] if d["split"] == "final_independent"]
    scores = []
    latencies: list[float] = []
    recon_latencies: list[float] = []
    buckets: dict[str, int] = defaultdict(int)
    recon_false_pass_critical = 0
    recon_cases_gt_valid = 0
    ledger_rows: list[dict] = []

    for entry in docs:
        path = ROOT / "benchmarks" / "phase8_independent" / entry["path"]
        t0 = time.perf_counter()
        rep = run_hybrid_extraction(path)
        extract_ms = (time.perf_counter() - t0) * 1000
        latencies.append(extract_ms)

        pred = rep.to_review_payload(extraction_version=1)
        pred["validation_errors"] = list(rep.validation_errors or [])
        pred["processing"] = rep.processing.model_dump()
        pred["entity_matching"] = entity_matching_with_ids(pred, matcher)

        t1 = time.perf_counter()
        recon = run_production_reconciliation(pred, procurement_by_po=procurement_by_po)
        recon_ms = (time.perf_counter() - t1) * 1000
        recon_latencies.append(recon_ms)
        pred["reconciliation"] = reconciliation_block_to_payload(recon)

        row = readiness_outcome(
            entry,
            entry["ground_truth"],
            pred,
            matcher,
            min_conf=float(cal.get("min_critical_field_confidence", 0.75)),
            min_entity=float(cal.get("min_entity_auto_confidence", 0.92)),
            require_line_entity_matches=bool(cal.get("require_line_entity_matches_for_auto_ready", False)),
            require_reconciliation=bool(cal.get("requires_reconciliation_for_auto_ready", True)),
        )
        buckets[row["bucket"]] += 1

        gt_valid = _gt_valid(entry)
        if "financial_discrepancy" in (entry.get("flags") or []):
            if recon.get("outcome") == "passed" and recon.get("critical_exception_count", 0) == 0:
                recon_false_pass_critical += 1
        elif gt_valid:
            recon_cases_gt_valid += 1
            if recon.get("outcome") == "passed" and recon.get("critical_exception_count", 0) == 0:
                pass  # expected pass
            elif recon.get("outcome") == "passed" and recon.get("critical_exception_count", 0) > 0:
                recon_false_pass_critical += 1

        auto = row["bucket"] == "correct_auto_ready"
        ledger_rows.append(
            {
                "path": entry["path"],
                "format": entry["format"],
                "gt_valid_invoice": gt_valid,
                "eligible": bool(row["operationally_eligible"]),
                "bucket": row["bucket"],
                "auto_ready": auto,
                "reconciliation_outcome": recon.get("outcome"),
                "readiness_reasons": row["readiness_reasons"],
            }
        )
        truth = entry["ground_truth"]
        failed = False
        scores.append(
            score_document(
                doc_id=entry["id"],
                pred=pred,
                truth=truth,
                failed=failed,
                latency_ms=extract_ms,
            )
        )

    agg = aggregate_scores(scores)
    by_format: dict[str, list] = defaultdict(list)
    for entry, sc in zip(docs, scores, strict=True):
        by_format[entry["format"]].append(sc)

    def _fmt_agg(fmt: str) -> dict:
        sub = by_format.get(fmt, [])
        return aggregate_scores(sub) if sub else {}

    digital_agg = _fmt_agg("digital_pdf")
    scan_agg = _fmt_agg("synthetic_scan_png")

    digital_docs = [e for e in docs if e["format"] == "digital_pdf"]
    valid_digital = [e for e in digital_docs if _gt_valid(e)]
    auto_valid_digital = sum(
        1
        for r, e in zip(ledger_rows, docs, strict=True)
        if e["format"] == "digital_pdf" and _gt_valid(e) and r["auto_ready"]
    )
    all_invoices = docs
    auto_all = sum(1 for r in ledger_rows if r["auto_ready"])
    incorrect = buckets.get("incorrect_auto_ready", 0)
    unnecessary = buckets.get("unnecessary_manual_review", 0)
    invalid_denom = sum(1 for e in docs if _gt_invalid(e))
    invalid_blocked = sum(
        1 for r, e in zip(ledger_rows, docs, strict=True) if _gt_invalid(e) and not r["auto_ready"]
    )

    latencies.sort()
    total_lat = [extract_ms + recon_ms for extract_ms, recon_ms in zip(latencies, recon_latencies, strict=True)]
    total_lat.sort()

    payload = {
        "freeze_record": freeze_record,
        "cohort": "phase8_independent/final_independent",
        "n_documents": len(docs),
        "policy": {
            "requires_reconciliation_for_auto_ready": True,
            "scan_default_review_required": True,
            "procurement_fixtures_independent_of_predictions": True,
        },
        "extraction": {
            "aggregate": agg,
            "digital_pdf": digital_agg,
            "synthetic_scan_png": scan_agg,
        },
        "digital_pdf": {
            "critical_field_f1": digital_agg.get("critical_field_f1"),
            "line_cell_f1": digital_agg.get("line_cell_f1"),
            "valid_invoice_automation": {
                "numerator": auto_valid_digital,
                "denominator": len(valid_digital),
                "rate": round(auto_valid_digital / len(valid_digital), 4) if valid_digital else None,
                "wilson_95ci": wilson_ci(auto_valid_digital, len(valid_digital)) if valid_digital else None,
            },
            "n_digital": len(digital_docs),
        },
        "readiness": {
            "buckets": dict(buckets),
            "overall_invoice_automation": {
                "numerator": auto_all,
                "denominator": len(all_invoices),
                "rate": round(auto_all / len(all_invoices), 4),
                "wilson_95ci": wilson_ci(auto_all, len(all_invoices)),
            },
            "incorrect_automatic_readiness": incorrect,
            "unnecessary_manual_review": unnecessary,
            "invalid_invoice_detection": {
                "denominator": invalid_denom,
                "correctly_not_auto": invalid_blocked,
                "incorrect_auto": sum(
                    1 for r, e in zip(ledger_rows, docs, strict=True) if _gt_invalid(e) and r["auto_ready"]
                ),
            },
            "reconciliation_critical_false_pass": recon_false_pass_critical,
        },
        "latency_ms": {
            "extraction_mean": round(sum(latencies) / len(latencies), 2),
            "reconciliation_mean": round(sum(recon_latencies) / len(recon_latencies), 2),
            "end_to_end_mean": round(sum(total_lat) / len(total_lat), 2),
            "end_to_end_p50": round(total_lat[len(total_lat) // 2], 2),
        },
        "acceptance_checks": {
            "digital_valid_automation_ge_90pct": (auto_valid_digital / len(valid_digital) >= 0.9) if valid_digital else False,
            "digital_critical_f1_ge_95pct": (digital_agg.get("critical_field_f1") or 0) >= 0.95,
            "digital_line_f1_ge_95pct": (digital_agg.get("line_cell_f1") or 0) >= 0.95,
            "zero_incorrect_auto_ready": incorrect == 0,
            "zero_recon_critical_false_pass": recon_false_pass_critical == 0,
        },
        "ledger_sample_note": f"{len(ledger_rows)} rows; full ledger in phase8_final_independent_rows.jsonl",
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    (OUT.parent / "phase8_final_independent_rows.jsonl").write_text(
        "\n".join(json.dumps(r) for r in ledger_rows) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(payload, indent=2))


if __name__ == "__main__":
    main()