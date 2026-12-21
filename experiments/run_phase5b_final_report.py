"""Consolidate Phase 5B verified benchmark artifacts into one reproducible report."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "experiments" / "output" / "phase5b_final_benchmark_report.json"
OUTPUT_DIR = ROOT / "experiments" / "output"

ARTIFACTS = {
    "phase5_held_out_evaluation": "phase5_held_out_evaluation.json",
    "phase5b_sealed_evaluation": "phase5b_sealed_evaluation.json",
    "phase5b_calibration_metrics": "phase5b_calibration_metrics.json",
    "phase5_extraction_dev_compare": "phase5_extraction_dev_compare.json",
    "phase5_e2e_performance": "phase5_e2e_performance.json",
    "phase5_async_reliability": "phase5_async_reliability.json",
    "phase5_erp_reliability": "phase5_erp_reliability.json",
    "phase5b_security_verification": "phase5b_security_verification.json",
}


def _load(name: str) -> dict | None:
    path = OUTPUT_DIR / name
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def _pytest_summary() -> dict:
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "apps/api/tests", "apps/workers/tests", "apps/intelligence/tests", "-q", "--tb=no"],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        env={**dict(__import__("os").environ), "PYTHONPATH": "apps/api/src;apps/workers/src;apps/intelligence/src"},
    )
    tail = (proc.stdout or "").strip().splitlines()
    return {"exit_code": proc.returncode, "summary_line": tail[-1] if tail else "", "passed": proc.returncode == 0}


def main() -> None:
    loaded = {k: _load(v) for k, v in ARTIFACTS.items()}
    report = {
        "phase": "5b",
        "artifacts_present": {k: v is not None for k, v in loaded.items()},
        "evaluation_cohorts": {
            "phase5_held_out_historical": loaded.get("phase5_held_out_evaluation"),
            "phase5b_sealed_independent": loaded.get("phase5b_sealed_evaluation"),
        },
        "approval_readiness": loaded.get("phase5b_calibration_metrics"),
        "extraction_dev_optimization": loaded.get("phase5_extraction_dev_compare"),
        "e2e_performance": loaded.get("phase5_e2e_performance"),
        "async_reliability": loaded.get("phase5_async_reliability"),
        "erp_reliability": loaded.get("phase5_erp_reliability"),
        "security": loaded.get("phase5b_security_verification"),
        "automated_tests": _pytest_summary(),
        "reproduce": {
            "calibration": ".venv\\Scripts\\python.exe experiments\\run_phase5b_calibration_metrics.py",
            "sealed_eval": "$env:PRISM_EVAL_SEALED=1; .venv\\Scripts\\python.exe experiments\\run_phase5b_sealed_evaluation.py",
        },
    }
    OUT.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({"wrote": str(OUT), "tests": report["automated_tests"]}, indent=2))


if __name__ == "__main__":
    main()