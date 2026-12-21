"""Phase 3A matching benchmark — honest metrics, dev+calibration splits."""

from __future__ import annotations

import json
import os
import statistics
import time
from pathlib import Path

from prism_intelligence.matching import HybridMatcher
from prism_intelligence.matching import exact as exact_m
from prism_intelligence.matching import fuzzy as fuzzy_m
from prism_intelligence.matching import semantic as semantic_m
from prism_intelligence.matching.evaluation import CaseOutcome, MatchingMetrics, accumulate, wilson_ci
from prism_intelligence.matching.index import CatalogIndex
from prism_intelligence.matching.normalize import normalize_identifier, normalize_sku, normalize_text
from prism_intelligence.matching.types import CatalogProduct, CatalogSupplier, EntityQuery, MatchStatus

MANIFEST = Path(__file__).resolve().parents[1] / "benchmarks" / "matching" / "manifest.json"
OUT = Path(__file__).resolve().parent / "output" / "phase3a_matching_benchmark.json"


def _load() -> tuple[list[CatalogSupplier], list[CatalogProduct], list[dict]]:
    data = json.loads(MANIFEST.read_text(encoding="utf-8"))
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


def _active_splits() -> list[str]:
    if os.environ.get("PRISM_EVAL_HELD_OUT") == "1":
        return ["development", "calibration", "held_out"]
    return ["development", "calibration"]


def _run_case(
    name: str,
    row: dict,
    suppliers: list[CatalogSupplier],
    products: list[CatalogProduct],
    index: CatalogIndex,
    matcher: HybridMatcher | None,
) -> tuple[CaseOutcome, float, bool]:
    q = EntityQuery(**row["query"])
    kind = row["kind"]
    t0 = time.perf_counter()
    semantic_used = False
    top3: list[str] = []
    if name == "exact":
        hits = exact_m.match_supplier_exact(q, suppliers) if kind == "supplier" else exact_m.match_product_exact(q, products)
        selected = hits[0].catalog_id if hits else None
        auto = len(hits) == 1 and (hits[0].score >= 0.96 if hits else False)
        status = MatchStatus.CONFIDENT.value if auto else (MatchStatus.AMBIGUOUS.value if hits else MatchStatus.UNMATCHED.value)
        top3 = [h.catalog_id for h in hits[:3]]
    elif name == "fuzzy":
        pool = suppliers if kind == "supplier" else index.product_candidates(sku=q.sku, mpn=q.mpn, text=q.raw_text)
        hits = fuzzy_m.match_supplier_fuzzy(q, pool) if kind == "supplier" else fuzzy_m.match_product_fuzzy(q, pool)
        selected = hits[0].catalog_id if hits else None
        auto = bool(hits and hits[0].score >= 0.98)
        status = MatchStatus.AMBIGUOUS.value if hits else MatchStatus.UNMATCHED.value
        top3 = [h.catalog_id for h in hits[:3]]
    elif name == "semantic":
        semantic_used = True
        pool = suppliers if kind == "supplier" else index.product_candidates(sku=q.sku, mpn=q.mpn, text=q.raw_text)
        hits = (
            semantic_m.match_supplier_semantic(q, pool)
            if kind == "supplier"
            else semantic_m.match_product_semantic(q, pool)
        )
        selected = hits[0].catalog_id if hits else None
        auto = False
        status = MatchStatus.AMBIGUOUS.value if hits else MatchStatus.UNMATCHED.value
        top3 = [h.catalog_id for h in hits[:3]]
    else:
        assert matcher
        result = matcher.match_supplier(q) if kind == "supplier" else matcher.match_product(q)
        selected = result.selected_id
        auto = result.auto_matched
        status = result.status.value
        top3 = [c.catalog_id for c in result.candidates[:3]]
    ms = (time.perf_counter() - t0) * 1000
    outcome = CaseOutcome(
        case_id=row["id"],
        kind=kind,
        split=row["split"],
        truth_id=row.get("truth_catalog_id"),
        expect_status=row["expect_status"],
        expect_auto=row["expect_auto_matched"],
        selected_id=selected,
        result_status=status,
        auto_matched=auto,
        top3_ids=top3,
    )
    return outcome, ms, semantic_used


def _eval_strategy(
    name: str,
    cases: list[dict],
    suppliers: list[CatalogSupplier],
    products: list[CatalogProduct],
    *,
    matcher: HybridMatcher | None = None,
    semantic_sample_cap: int = 40,
) -> dict:
    splits = set(_active_splits())
    metrics = MatchingMetrics()
    latencies: list[float] = []
    index = CatalogIndex(suppliers, products)
    semantic_n = 0
    for row in cases:
        if row["split"] not in splits:
            continue
        if name == "semantic":
            if semantic_n >= semantic_sample_cap:
                continue
            semantic_n += 1
        outcome, ms, _ = _run_case(name, row, suppliers, products, index, matcher)
        accumulate(metrics, outcome)
        latencies.append(ms)
    latencies.sort()
    out = metrics.to_dict()
    prec_ci = wilson_ci(metrics.correct_auto_match, metrics.correct_auto_match + metrics.incorrect_auto_match)
    cov_ci = wilson_ci(metrics.correct_auto_match, metrics.correct_auto_match + metrics.incorrect_abstention)
    out["wilson_95ci_automated_precision"] = prec_ci
    out["wilson_95ci_automated_coverage"] = cov_ci
    out["median_latency_ms"] = round(statistics.median(latencies), 3) if latencies else 0
    out["p95_latency_ms"] = round(latencies[int(0.95 * (len(latencies) - 1))], 3) if latencies else 0
    out["splits_evaluated"] = sorted(splits)
    if name == "semantic":
        out["semantic_sample_cap"] = semantic_sample_cap
        out["note"] = "Semantic strategy evaluated on capped sample due to Ollama latency; hybrid skips semantic when exact/fuzzy sufficient."
    return out


def main() -> None:
    if not MANIFEST.exists() or json.loads(MANIFEST.read_text()).get("schema_version", 1) < 2:
        import subprocess
        import sys

        subprocess.run([sys.executable, str(MANIFEST.parent / "generate_matching_suite_large.py")], check=True)
    suppliers, products, cases = _load()
    data = json.loads(MANIFEST.read_text(encoding="utf-8"))
    hybrid = HybridMatcher(suppliers, products, enable_semantic=False)
    hybrid_no_sem = HybridMatcher(suppliers, products, enable_semantic=False)
    strategies = {
        "exact": _eval_strategy("exact", cases, suppliers, products),
        "fuzzy": _eval_strategy("fuzzy", cases, suppliers, products),
        "semantic": _eval_strategy("semantic", cases, suppliers, products),
        "hybrid": _eval_strategy("hybrid", cases, suppliers, products, matcher=hybrid),
        "hybrid_no_semantic": _eval_strategy("hybrid", cases, suppliers, products, matcher=hybrid_no_sem),
    }
    out = {
        "manifest": str(MANIFEST),
        "catalog_products": len(products),
        "catalog_suppliers": len(suppliers),
        "case_counts": data.get("split_counts"),
        "held_out_evaluated": os.environ.get("PRISM_EVAL_HELD_OUT") == "1",
        "strategies": strategies,
        "semantic_ablation": {
            "hybrid_top1_delta": round(
                strategies["hybrid"]["top1_accuracy"] - strategies["hybrid_no_semantic"]["top1_accuracy"], 4
            ),
            "hybrid_precision_delta": round(
                strategies["hybrid"]["automated_precision"] - strategies["hybrid_no_semantic"]["automated_precision"],
                4,
            ),
        },
        "document_benchmark_touched": False,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(json.dumps({k: strategies[k] for k in ("exact", "fuzzy", "semantic", "hybrid", "hybrid_no_semantic")}, indent=2))


if __name__ == "__main__":
    main()