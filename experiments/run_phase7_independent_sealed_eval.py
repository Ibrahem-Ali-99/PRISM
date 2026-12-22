"""Independent sealed eval — phase7_entity_eval sealed partition, frozen Phase 7 config."""

from __future__ import annotations

import json
import os
import sys
import time
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from experiments.benchmark_eval import entity_matching_block, load_production_matcher, readiness_outcome
from prism_intelligence.evaluation import aggregate_scores, score_document
from prism_intelligence.matching.evaluation import wilson_ci
from prism_intelligence.pipeline import run_hybrid_extraction

FROZEN_PATH = ROOT / "experiments" / "phase7_frozen_config.json"
DOC_MANIFEST = ROOT / "benchmarks" / "phase7_entity_eval" / "document_manifest.json"
SUITE_ROOT = ROOT / "benchmarks" / "phase7_entity_eval"
OUT = ROOT / "experiments" / "output" / "phase7_independent_sealed_evaluation.json"

_TOL = Decimal("0.05")


def _resolve(rel: str) -> Path:
    return (SUITE_ROOT / rel).resolve()


def _gt_valid(entry: dict) -> bool:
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


def _gt_invalid(entry: dict) -> bool:
    return entry["ground_truth"].get("document_type") == "invoice" and not _gt_valid(entry)


def main() -> None:
    if os.environ.get("PRISM_EVAL_PHASE7_SEALED") != "1":
        raise SystemExit("Set PRISM_EVAL_PHASE7_SEALED=1 for independent sealed run.")
    os.environ.setdefault("PRISM_FINANCIAL_RECOVERY", "1")
    os.environ.setdefault("PRISM_TABLE_EXTRACT", "1")
    frozen = json.loads(FROZEN_PATH.read_text(encoding="utf-8"))
    cal = frozen.get("calibration", {})
    matcher = load_production_matcher(frozen=frozen)
    manifest = json.loads(DOC_MANIFEST.read_text(encoding="utf-8"))
    # Load GT from source manifests
    suite_gt = {
        d["path"]: d
        for d in json.loads((ROOT / "benchmarks" / "suite" / "manifest.json").read_text(encoding="utf-8"))["documents"]
    }
    sealed_gt = {
        d["path"]: d
        for d in json.loads((ROOT / "benchmarks" / "phase7_sealed" / "manifest.json").read_text(encoding="utf-8"))[
            "documents"
        ]
    }

    docs = [d for d in manifest["documents"] if d["split"] == "sealed" and d.get("source") in {"suite", "phase7_sealed"}]
    scores = []
    latencies: list[float] = []
    buckets: dict[str, int] = defaultdict(int)
    valid_inv = _counts()
    all_inv = _counts()
    invalid_inv = _counts()
    by_format: dict[str, list] = defaultdict(list)

    for doc in docs:
        if doc["source"] == "suite":
            src_path = doc["path"].replace("../suite/", "")
            entry = suite_gt[src_path]
        else:
            src_path = doc["path"].replace("../phase7_sealed/", "")
            entry = sealed_gt[src_path]
        entry = {**entry, "path": doc["path"], "flags": entry.get("flags") or []}
        path = _resolve(doc["path"])
        t0 = time.perf_counter()
        failed = False
        try:
            rep = run_hybrid_extraction(path)
            pred = rep.to_review_payload(extraction_version=1)
            latency = rep.processing.latency_ms or (time.perf_counter() - t0) * 1000
        except Exception as exc:  # noqa: BLE001
            pred = {"fields": {}, "line_items": [], "processing_error": repr(exc)}
            latency = (time.perf_counter() - t0) * 1000
            failed = True
        latencies.append(latency)
        truth = entry["ground_truth"]
        scores.append(
            score_document(doc_id=entry["id"], pred=pred, truth=truth, failed=failed, latency_ms=latency)
        )
        pred["entity_matching"] = entity_matching_block(pred, matcher)
        row = readiness_outcome(
            entry,
            truth,
            pred,
            matcher,
            min_conf=float(cal.get("min_critical_field_confidence", 0.75)),
            min_entity=float(cal.get("min_entity_auto_confidence", 0.92)),
            require_line_entity_matches=bool(cal.get("require_line_entity_matches_for_auto_ready", False)),
            require_reconciliation=bool(cal.get("requires_reconciliation_for_auto_ready", False)),
        )
        buckets[row["bucket"]] += 1
        if truth.get("document_type") == "invoice":
            _bump(all_inv, row["bucket"])
            if _gt_valid(entry):
                _bump(valid_inv, row["bucket"])
            if _gt_invalid(entry):
                _bump(invalid_inv, row["bucket"])
        by_format[entry.get("format", doc.get("format", "unknown"))].append(scores[-1])

    agg = aggregate_scores(scores)
    n = len(docs) or 1

    def rate(c) -> dict:
        return {
            "numerator": c["auto"],
            "denominator": c["n"],
            "rate": round(c["auto"] / c["n"], 4) if c["n"] else None,
            "wilson_95ci": wilson_ci(c["auto"], c["n"]) if c["n"] else None,
        }

    payload = {
        "frozen_config": frozen,
        "partition": "phase7_entity_eval/sealed",
        "n_documents": len(docs),
        "extraction": {
            "aggregate": agg,
            "by_format": {fmt: aggregate_scores(rs) for fmt, rs in by_format.items()},
            "critical_field_f1": agg["critical_field_f1"],
            "line_cell_f1": agg["line_cell_f1"],
        },
        "readiness": {
            "buckets": dict(buckets),
            "incorrect_automatic_readiness": buckets.get("incorrect_auto_ready", 0),
            "unnecessary_manual_review": buckets.get("unnecessary_manual_review", 0),
            "overall_invoice_automation": rate(all_inv),
            "valid_invoice_automation": rate(valid_inv),
            "invalid_invoice_blocked": {
                "correct_block": invalid_inv["n"] - invalid_inv["incorrect_auto"],
                "denominator": invalid_inv["n"],
                "incorrect_auto": invalid_inv["incorrect_auto"],
            },
        },
        "latency_ms": {
            "mean": round(sum(latencies) / n, 2),
            "p50": round(sorted(latencies)[len(latencies) // 2], 2) if latencies else None,
        },
        "note": "Matching via production catalog only; GT used for extraction F1 and validity labels only.",
    }
    OUT.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(json.dumps(payload, indent=2))


def _counts() -> dict:
    return {"n": 0, "auto": 0, "incorrect_auto": 0}


def _bump(c: dict, bucket: str) -> None:
    c["n"] += 1
    if bucket == "correct_auto_ready":
        c["auto"] += 1
    elif bucket == "incorrect_auto_ready":
        c["incorrect_auto"] += 1


if __name__ == "__main__":
    main()