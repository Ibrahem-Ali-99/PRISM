"""Serve recorded benchmark artifacts for Analytics / Evaluation Lab (no synthetic metrics)."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, status

from prism_api.deps import require_roles
from prism_api.models import User, UserRole

router = APIRouter(prefix="/benchmarks", tags=["benchmarks"])

_OUTPUT = Path(__file__).resolve().parents[5] / "experiments" / "output"
_FROZEN = Path(__file__).resolve().parents[5] / "experiments" / "phase5_frozen_config.json"
_FROZEN_5B = Path(__file__).resolve().parents[5] / "experiments" / "phase5b_frozen_config.json"

_ARTIFACTS: dict[str, str] = {
    "phase5_held_out": "phase5_held_out_evaluation.json",
    "phase5_e2e_performance": "phase5_e2e_performance.json",
    "phase5_async_reliability": "phase5_async_reliability.json",
    "phase5_extraction_dev": "phase5_extraction_dev_compare.json",
    "phase5_calibration": "phase5_calibration_metrics.json",
    "phase5b_sealed": "phase5b_sealed_evaluation.json",
    "phase5b_calibration": "phase5b_calibration_metrics.json",
    "phase5b_final_report": "phase5b_final_benchmark_report.json",
    "phase5c_sealed": "phase5c_sealed_evaluation.json",
    "phase5c_readiness": "phase5c_readiness_evaluation.json",
    "phase5d_sealed": "phase5d_sealed_evaluation.json",
    "phase5d_readiness": "phase5d_readiness_evaluation.json",
    "phase3a_matching": "phase3a_matching_benchmark.json",
    "phase3b_reconciliation": "phase3b_reconciliation_benchmark.json",
    "phase2c_extraction": "phase2c_benchmark.json",
    "phase4b_fresh_integration": "phase4b_fresh_integration.json",
}


def _load_json(name: str) -> dict:
    path = _OUTPUT / name
    if not path.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Artifact missing: {name}")
    return json.loads(path.read_text(encoding="utf-8"))


@router.get("/lab")
def evaluation_lab(
    user: User = Depends(require_roles(UserRole.ADMIN, UserRole.REVIEWER)),
) -> dict:
    del user
    available: dict[str, bool] = {}
    summaries: dict[str, dict] = {}
    for key, filename in _ARTIFACTS.items():
        path = _OUTPUT / filename
        available[key] = path.is_file()
        if not path.is_file():
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        if key == "phase5_held_out":
            summaries[key] = {
                "frozen_config": str(_FROZEN) if _FROZEN.is_file() else None,
                "manifest_verification": data.get("manifest_verification"),
                "extraction": data.get("extraction", {}).get("held_out"),
                "matching": data.get("matching", {}).get("hybrid", {}).get("held_out"),
                "reconciliation": data.get("reconciliation"),
            }
        elif key == "phase5_e2e_performance":
            summaries[key] = {b: data.get("batches", {}).get(str(b)) for b in (10, 50, 100)}
        elif key == "phase5_async_reliability":
            summaries[key] = {k: data.get(k) for k in ("redis_ok", "celery_consumer_ok", "async_job_succeeded", "sync_fallback_used", "worker_interruption_test")}
        elif key == "phase5b_sealed":
            summaries[key] = {
                "manifest_verification": data.get("manifest_verification"),
                "extraction": data.get("extraction", {}).get("aggregate"),
                "cohort": data.get("cohort"),
            }
        elif key == "phase5b_calibration":
            summaries[key] = data.get("phase5b_all_documents") or data
        elif key == "phase5b_final_report":
            summaries[key] = {
                "artifacts_present": data.get("artifacts_present"),
                "automated_tests": data.get("automated_tests"),
            }
        else:
            summaries[key] = {k: data[k] for k in list(data.keys())[:12] if k != "strategies"}
    frozen = None
    if _FROZEN.is_file():
        frozen = json.loads(_FROZEN.read_text(encoding="utf-8"))
    frozen_5b = json.loads(_FROZEN_5B.read_text(encoding="utf-8")) if _FROZEN_5B.is_file() else None
    return {
        "artifacts_available": available,
        "summaries": summaries,
        "frozen_config": frozen,
        "frozen_config_phase5b": frozen_5b,
        "note": "Metrics are read from experiments/output JSON only; held-out=PRISM_EVAL_HELD_OUT=1; sealed=PRISM_EVAL_SEALED=1.",
    }


@router.get("/artifact/{artifact_key}")
def benchmark_artifact(
    artifact_key: str,
    user: User = Depends(require_roles(UserRole.ADMIN, UserRole.REVIEWER)),
) -> dict:
    del user
    if artifact_key not in _ARTIFACTS:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Unknown artifact")
    return _load_json(_ARTIFACTS[artifact_key])