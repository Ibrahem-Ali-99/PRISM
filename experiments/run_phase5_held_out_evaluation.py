"""Phase 5 independent held-out evaluation — frozen config, honest denominators, Wilson 95% CIs."""

from __future__ import annotations

import json
import os
import statistics
import time
from collections import defaultdict
from pathlib import Path

from prism_intelligence.evaluation import DocumentScore, aggregate_scores, score_document
from prism_intelligence.matching import HybridMatcher
from prism_intelligence.matching.evaluation import MatchingMetrics, accumulate, wilson_ci
from prism_intelligence.matching.index import CatalogIndex
from prism_intelligence.matching.normalize import normalize_identifier, normalize_sku, normalize_text
from prism_intelligence.matching.types import CatalogProduct, CatalogSupplier, EntityQuery
from prism_intelligence.pipeline import run_hybrid_extraction
from prism_intelligence.reconciliation.engine import ThreeWayReconciliationEngine
from prism_intelligence.reconciliation.types import (
    GoodsReceiptLineSnapshot,
    GoodsReceiptSnapshot,
    InvoiceLineSnapshot,
    InvoiceSnapshot,
    PurchaseOrderLineSnapshot,
    PurchaseOrderSnapshot,
    ReconciliationContext,
    TolerancePolicyConfig,
)

ROOT = Path(__file__).resolve().parents[1]
FROZEN = ROOT / "experiments" / "phase5_frozen_config.json"
OUT = ROOT / "experiments" / "output" / "phase5_held_out_evaluation.json"
SUITE_MANIFEST = ROOT / "benchmarks" / "suite" / "manifest.json"
MATCH_MANIFEST = ROOT / "benchmarks" / "matching" / "manifest.json"
RECON_MANIFEST = ROOT / "benchmarks" / "reconciliation" / "manifest.json"


def _verify_manifest_counts() -> dict:
    suite = json.loads(SUITE_MANIFEST.read_text(encoding="utf-8"))
    match = json.loads(MATCH_MANIFEST.read_text(encoding="utf-8"))
    recon = json.loads(RECON_MANIFEST.read_text(encoding="utf-8"))
    expected = {"extraction_held_out": 33, "matching_held_out": 61, "reconciliation_held_out": 26}
    actual = {
        "extraction_held_out": sum(1 for d in suite["documents"] if d["split"] == "held_out"),
        "matching_held_out": sum(1 for c in match["cases"] if c["split"] == "held_out"),
        "reconciliation_held_out": sum(1 for c in recon["cases"] if c["split"] == "held_out"),
    }
    return {"expected": expected, "actual": actual, "match": actual == expected}


def _wilson_rate(successes: int, trials: int) -> dict:
    if trials <= 0:
        return {"rate": None, "n": trials, "wilson_95ci": None}
    return {
        "rate": round(successes / trials, 4),
        "n": trials,
        "wilson_95ci": wilson_ci(successes, trials),
    }


def _run_extraction_held_out() -> dict:
    suite = json.loads(SUITE_MANIFEST.read_text(encoding="utf-8"))
    cohort = [d for d in suite["documents"] if d["split"] == "held_out"]
    rows: list[DocumentScore] = []
    for entry in cohort:
        path = ROOT / "benchmarks" / "suite" / entry["path"]
        truth = entry["ground_truth"]
        failed = False
        t0 = time.perf_counter()
        try:
            rep = run_hybrid_extraction(path)
            pred = rep.to_review_payload(extraction_version=1)
            latency = rep.processing.latency_ms or (time.perf_counter() - t0) * 1000
        except Exception as exc:  # noqa: BLE001
            pred = {"fields": {}, "line_items": [], "processing_error": repr(exc)}
            latency = (time.perf_counter() - t0) * 1000
            failed = True
        rows.append(
            score_document(
                doc_id=entry["id"],
                pred=pred,
                truth=truth,
                failed=failed,
                latency_ms=latency,
            )
        )
    agg = aggregate_scores(rows)
    by_format: dict[str, list[DocumentScore]] = defaultdict(list)
    for row, entry in zip(rows, cohort, strict=True):
        by_format[entry["format"]].append(row)
    cls_ok = sum(1 for r in rows if r.classification_ok)
    failed_n = sum(1 for r in rows if r.failed)
    return {
        "n_documents": len(rows),
        "aggregate": agg,
        "classification": _wilson_rate(cls_ok, len(rows)),
        "failure_rate": _wilson_rate(failed_n, len(rows)),
        "by_format": {k: aggregate_scores(v) for k, v in by_format.items()},
    }


def _load_matching_catalog() -> tuple[list[CatalogSupplier], list[CatalogProduct], list[dict]]:
    data = json.loads(MATCH_MANIFEST.read_text(encoding="utf-8"))
    suppliers = [
        CatalogSupplier(
            id=s["id"],
            tenant_id=s["tenant_id"],
            name=s["name"],
            normalized_name=normalize_text(s["name"]),
            aliases=s.get("aliases", []),
        )
        for s in data["catalog"]["suppliers"]
    ]
    products = [
        CatalogProduct(
            id=p["id"],
            tenant_id=p["tenant_id"],
            name=p["name"],
            sku=p.get("sku"),
            normalized_sku=normalize_sku(p.get("sku")),
            mpn=p.get("mpn"),
            normalized_mpn=normalize_identifier(p.get("mpn")),
            uom=p.get("uom"),
            specs=p.get("specs", {}),
            supplier_ids=p.get("supplier_ids", []),
            supplier_skus=p.get("supplier_skus", {}),
            aliases=p.get("aliases", []),
        )
        for p in data["catalog"]["products"]
    ]
    return suppliers, products, data["cases"]


def _run_matching_held_out() -> dict:
    suppliers, products, cases = _load_matching_catalog()
    frozen = json.loads(FROZEN.read_text(encoding="utf-8"))
    enable_sem = frozen.get("entity_matching", {}).get("enable_semantic", False)
    matcher = HybridMatcher(suppliers, products, enable_semantic=enable_sem)
    metrics = MatchingMetrics()
    latencies: list[float] = []
    for row in cases:
        if row["split"] != "held_out":
            continue
        q = EntityQuery(**row["query"])
        kind = row["kind"]
        t0 = time.perf_counter()
        result = matcher.match_supplier(q) if kind == "supplier" else matcher.match_product(q)
        latencies.append((time.perf_counter() - t0) * 1000)
        from prism_intelligence.matching.evaluation import CaseOutcome

        accumulate(
            metrics,
            CaseOutcome(
                case_id=row["id"],
                kind=kind,
                split=row["split"],
                truth_id=row.get("truth_catalog_id"),
                expect_status=row["expect_status"],
                expect_auto=row["expect_auto_matched"],
                selected_id=result.selected_id,
                result_status=result.status.value,
                auto_matched=result.auto_matched,
                top3_ids=[c.catalog_id for c in result.candidates[:3]],
            ),
        )
    latencies.sort()
    out = metrics.to_dict()
    auto_trials = metrics.correct_auto_match + metrics.incorrect_auto_match
    out["held_out"] = {
        "wilson_95ci_automated_precision": wilson_ci(metrics.correct_auto_match, auto_trials),
        "wilson_95ci_top1_accuracy": wilson_ci(metrics.top1_correct, metrics.cases_with_truth),
        "median_latency_ms": round(statistics.median(latencies), 3) if latencies else 0,
        "p95_latency_ms": round(latencies[int(0.95 * (len(latencies) - 1))], 3) if len(latencies) > 1 else 0,
    }
    return out


def _d(s: str):
    from decimal import Decimal

    return Decimal(str(s))


def _recon_context(raw: dict) -> ReconciliationContext:
    inv = raw["invoice"]
    lines = [
        InvoiceLineSnapshot(
            id=ln["id"],
            line_index=ln["line_index"],
            product_id=ln.get("product_id"),
            po_line_id=ln.get("po_line_id"),
            description=ln.get("description", ""),
            quantity=_d(ln["quantity"]),
            unit_price=_d(ln["unit_price"]),
            uom_code=ln.get("uom_code"),
            line_subtotal=_d(ln.get("line_subtotal", "0")),
            entity_match_status=ln.get("entity_match_status"),
        )
        for ln in inv.get("lines", [])
    ]
    invoice = InvoiceSnapshot(
        id=inv["id"],
        supplier_id=inv["supplier_id"],
        invoice_number=inv["invoice_number"],
        currency=inv["currency"],
        po_reference=None,
        lines=lines,
        subtotal=_d(inv.get("subtotal", "0")),
        tax_total=_d(inv.get("tax_total", "0")),
        freight_total=_d(inv.get("freight_total", "0")),
        grand_total=_d(inv.get("grand_total", "0")),
        duplicate_of_invoice_id=inv.get("duplicate_of_invoice_id"),
    )
    po_snap = None
    if raw.get("purchase_order"):
        po = raw["purchase_order"]
        po_snap = PurchaseOrderSnapshot(
            id=po["id"],
            supplier_id=po["supplier_id"],
            name=po["name"],
            currency=po["currency"],
            lines=[
                PurchaseOrderLineSnapshot(
                    id=ln["id"],
                    product_id=ln["product_id"],
                    sequence=0,
                    ordered_qty=_d(ln["ordered_qty"]),
                    received_qty=_d(ln["received_qty"]),
                    previously_invoiced_qty=_d(ln.get("previously_invoiced_qty", "0")),
                    unit_price=_d(ln["unit_price"]),
                    uom_code=ln.get("uom_code", "ea"),
                    currency=po["currency"],
                )
                for ln in po.get("lines", [])
            ],
        )
    grs = []
    for gr in raw.get("goods_receipts", []):
        grs.append(
            GoodsReceiptSnapshot(
                id=gr["id"],
                supplier_id=gr["supplier_id"],
                po_id=gr["po_id"],
                lines=[
                    GoodsReceiptLineSnapshot(
                        id=ln["id"],
                        product_id=ln["product_id"],
                        po_line_id=ln.get("po_line_id"),
                        received_qty=_d(ln["received_qty"]),
                        returned_qty=_d(ln.get("returned_qty", "0")),
                    )
                    for ln in gr.get("lines", [])
                ],
            )
        )
    other = {k: _d(v) for k, v in (raw.get("other_invoiced_qty_by_po_line") or {}).items()}
    policy = TolerancePolicyConfig(
        quantity_abs_tolerance=_d("0.01"),
        quantity_pct_tolerance=_d("0.01"),
        unit_price_abs_tolerance=_d("0.02"),
        unit_price_pct_tolerance=_d("0.01"),
        line_amount_abs_tolerance=_d("0.06"),
        header_total_abs_tolerance=_d("0.15"),
    )
    return ReconciliationContext(
        invoice=invoice,
        purchase_order=po_snap,
        goods_receipts=grs,
        policy=policy,
        other_invoiced_qty_by_po_line=other,
    )


def _run_reconciliation_held_out() -> dict:
    data = json.loads(RECON_MANIFEST.read_text(encoding="utf-8"))
    engine = ThreeWayReconciliationEngine()
    correct = 0
    total = 0
    critical_expected = 0
    critical_detected = 0
    false_pass_critical = 0
    latencies: list[float] = []
    for case in data["cases"]:
        if case["split"] != "held_out":
            continue
        total += 1
        t0 = time.perf_counter()
        result = engine.reconcile(_recon_context(case))
        latencies.append((time.perf_counter() - t0) * 1000)
        if result.outcome.value == case["expect_outcome"]:
            correct += 1
        if case["expect_critical_exception"]:
            critical_expected += 1
            if any(e.severity == "critical" for e in result.exceptions):
                critical_detected += 1
            if result.outcome.value == "passed":
                false_pass_critical += 1
    latencies.sort()
    return {
        "cases_evaluated": total,
        "decision_accuracy": _wilson_rate(correct, total),
        "critical_detection": _wilson_rate(critical_detected, critical_expected),
        "critical_false_passes": false_pass_critical,
        "median_latency_ms": round(latencies[len(latencies) // 2], 3) if latencies else 0,
        "p95_latency_ms": round(latencies[int(len(latencies) * 0.95)], 3) if latencies else 0,
    }


def main() -> None:
    if os.environ.get("PRISM_EVAL_HELD_OUT") != "1":
        raise SystemExit("Set PRISM_EVAL_HELD_OUT=1 before running held-out evaluation.")
    if not FROZEN.is_file():
        raise SystemExit(f"Missing frozen config: {FROZEN}")
    frozen = json.loads(FROZEN.read_text(encoding="utf-8"))
    verification = _verify_manifest_counts()
    payload = {
        "phase": 5,
        "frozen_config_path": str(FROZEN),
        "frozen_config": frozen,
        "manifest_verification": verification,
        "extraction": {"held_out": _run_extraction_held_out()},
        "matching": {"hybrid": _run_matching_held_out()},
        "reconciliation": _run_reconciliation_held_out(),
        "note": "Held-out only; do not tune implementation against these results.",
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(json.dumps(payload, indent=2))


if __name__ == "__main__":
    main()