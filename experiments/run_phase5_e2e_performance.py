"""End-to-end pipeline performance — extraction → matching → reconciliation (in-process timing)."""

from __future__ import annotations

import json
import statistics
import time
from pathlib import Path

import psutil
from prism_intelligence.matching import HybridMatcher
from prism_intelligence.matching.normalize import normalize_identifier, normalize_sku, normalize_text
from prism_intelligence.matching.types import CatalogProduct, CatalogSupplier, EntityQuery
from prism_intelligence.pipeline import run_hybrid_extraction
from prism_intelligence.reconciliation.engine import ThreeWayReconciliationEngine

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "experiments" / "output" / "phase5_e2e_performance.json"
SUITE = ROOT / "benchmarks" / "suite"
MATCH_MANIFEST = ROOT / "benchmarks" / "matching" / "manifest.json"
RECON_MANIFEST = ROOT / "benchmarks" / "reconciliation" / "manifest.json"


def _load_matcher() -> HybridMatcher:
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
    return HybridMatcher(suppliers, products, enable_semantic=False)


def _percentile(vals: list[float], p: float) -> float:
    if not vals:
        return 0.0
    s = sorted(vals)
    idx = int(p * (len(s) - 1))
    return s[idx]


def _batch_paths(n: int) -> list[Path]:
    manifest = json.loads((SUITE / "manifest.json").read_text(encoding="utf-8"))
    dev = [d for d in manifest["documents"] if d["split"] == "development"]
    paths: list[Path] = []
    for i in range(n):
        entry = dev[i % len(dev)]
        paths.append(SUITE / entry["path"])
    return paths


def main() -> None:
    matcher = _load_matcher()
    recon_engine = ThreeWayReconciliationEngine()
    proc = psutil.Process()
    rss0 = proc.memory_info().rss
    batches: dict[str, dict] = {}
    for size in (10, 50, 100):
        latencies: list[float] = []
        failures = 0
        t_batch = time.perf_counter()
        for path in _batch_paths(size):
            t0 = time.perf_counter()
            try:
                rep = run_hybrid_extraction(path)
                payload = rep.to_review_payload(extraction_version=1)
                vendor = ((payload.get("fields") or {}).get("vendor") or {}).get("value") or ""
                matcher.match_supplier(EntityQuery(tenant_id="bench", raw_text=vendor, supplier_name=vendor))
                for line in payload.get("line_items") or []:
                    sku = line.get("sku") or line.get("description") or ""
                    matcher.match_product(EntityQuery(tenant_id="bench", raw_text=sku, sku=line.get("sku") or ""))
            except Exception:  # noqa: BLE001
                failures += 1
            latencies.append((time.perf_counter() - t0) * 1000)
        wall_s = time.perf_counter() - t_batch
        batches[str(size)] = {
            "documents": size,
            "failure_rate": round(failures / size, 4),
            "median_latency_ms": round(statistics.median(latencies), 2),
            "p95_latency_ms": round(_percentile(latencies, 0.95), 2),
            "throughput_docs_per_minute": round(size / max(wall_s, 0.001) * 60, 2),
            "batch_wall_seconds": round(wall_s, 3),
            "note": "Measured in-process pipeline latency; queue wait measured separately in phase5_async_reliability.",
        }
    recon_lat: list[float] = []
    for case in json.loads(RECON_MANIFEST.read_text(encoding="utf-8"))["cases"]:
        if case["split"] != "development" or len(recon_lat) >= 50:
            continue
        import importlib.util

        spec = importlib.util.spec_from_file_location(
            "phase5_held_out",
            ROOT / "experiments" / "run_phase5_held_out_evaluation.py",
        )
        mod = importlib.util.module_from_spec(spec)
        assert spec.loader
        spec.loader.exec_module(mod)
        t0 = time.perf_counter()
        recon_engine.reconcile(mod._recon_context(case))
        recon_lat.append((time.perf_counter() - t0) * 1000)
    payload = {
        "batches": batches,
        "resource_snapshot": {
            "rss_delta_mb": round((proc.memory_info().rss - rss0) / (1024 * 1024), 2),
            "cpu_percent_avg": round(proc.cpu_percent(interval=0.1), 2),
        },
        "reconciliation_dev_sample": {
            "n": len(recon_lat),
            "median_ms": round(statistics.median(recon_lat), 3) if recon_lat else 0,
        },
        "cost_disclaimer": "Processing costs are measured wall time on this machine; operational savings are not estimated here.",
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(json.dumps(payload, indent=2))


if __name__ == "__main__":
    main()