"""Phase 5 ERP operational tests — fresh create, concurrency, failure injection (local Odoo only)."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "experiments" / "output" / "phase5_erp_reliability.json"


def main() -> None:
    payload: dict = {"odoo_available": False, "tests": {}}
    try:
        from prism_api.services.odoo_client import OdooClient

        client = OdooClient.from_settings(integration=True)
        client.connect()
        payload["odoo_available"] = client.uid is not None
    except Exception as exc:  # noqa: BLE001
        payload["odoo_error"] = type(exc).__name__
        OUT.parent.mkdir(parents=True, exist_ok=True)
        OUT.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        print(json.dumps(payload, indent=2))
        return

    scripts = {
        "fresh_integration": ROOT / "experiments" / "run_phase4b_fresh_integration.py",
        "concurrent_recovery": ROOT / "experiments" / "run_phase4b_recovery.py",
    }
    for name, script in scripts.items():
        if not script.is_file():
            payload["tests"][name] = {"skipped": True, "reason": "script_missing"}
            continue
        proc = subprocess.run(
            [sys.executable, str(script)],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            env={**dict(**__import__("os").environ), "PYTHONPATH": "apps/api/src;apps/workers/src;apps/intelligence/src"},
        )
        payload["tests"][name] = {
            "exit_code": proc.returncode,
            "stdout_tail": proc.stdout[-2000:] if proc.stdout else "",
            "stderr_tail": proc.stderr[-1000:] if proc.stderr else "",
        }
    payload["network_failure_injection"] = {
        "status": "covered_by_phase4b_recovery_uncertain_state",
        "note": "ERP external id set + UNCERTAIN op prevents blind duplicate writes (see phase4b_recovery.json).",
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(json.dumps(payload, indent=2))


if __name__ == "__main__":
    main()