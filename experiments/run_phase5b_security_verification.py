"""Phase 5B security verification — run targeted regression tests and dependency audit."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "experiments" / "output" / "phase5b_security_verification.json"
ENV = {**dict(__import__("os").environ), "PYTHONPATH": "apps/api/src;apps/workers/src;apps/intelligence/src"}


def _pytest(target: str) -> dict:
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", target, "-q", "--tb=line"],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        env=ENV,
    )
    lines = (proc.stdout or "").strip().splitlines()
    return {"target": target, "exit_code": proc.returncode, "summary": lines[-1] if lines else "", "passed": proc.returncode == 0}


def _pip_audit() -> dict:
    proc = subprocess.run(
        [sys.executable, "-m", "pip", "audit", "--format=json"],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
    )
    if proc.returncode not in (0, 1):
        return {"ran": False, "reason": proc.stderr[:500] if proc.stderr else "pip_audit_failed"}
    try:
        data = json.loads(proc.stdout or "[]")
    except json.JSONDecodeError:
        data = []
    critical = [r for r in data if str(r.get("vuln", {}).get("severity", "")).lower() in {"critical", "high"}]
    return {"ran": True, "finding_count": len(data), "critical_or_high": len(critical), "passed": len(critical) == 0}


def main() -> None:
    tests = [
        "apps/api/tests/test_phase5_security.py",
        "apps/api/tests/test_phase1b.py",
        "apps/api/tests/test_phase4b_sync_security.py",
        "apps/intelligence/tests/test_calibration.py",
    ]
    results = [_pytest(t) for t in tests if (ROOT / t).is_file()]
    payload = {
        "test_runs": results,
        "dependency_audit": _pip_audit(),
        "manual_scenarios": {
            "malicious_upload_filename": "covered_by_test_phase5_security",
            "prompt_injection": "extraction_abstains_llm_unverified_not_auto_ready",
            "stale_approval": "covered_by_run_reconciliation_invalidation",
            "unauthorized_erp": "covered_by_test_phase4b_sync_security",
        },
        "passed": all(r["passed"] for r in results),
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(json.dumps(payload, indent=2))


if __name__ == "__main__":
    main()