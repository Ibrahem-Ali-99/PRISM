"""Phase 8: fresh Odoo + API async upload when stack is available; otherwise skip with reason."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
OUT = ROOT / "experiments" / "output" / "phase8_e2e_odoo_stack.json"


def main() -> None:
    report: dict = {"attempted": True, "status": "skipped"}
    try:
        import httpx

        r = httpx.get("http://127.0.0.1:8000/health", timeout=3.0)
        if r.status_code != 200:
            report["reason"] = f"api_health_{r.status_code}"
            OUT.write_text(json.dumps(report, indent=2), encoding="utf-8")
            print(json.dumps(report, indent=2))
            return
    except Exception as exc:  # noqa: BLE001
        report["reason"] = f"api_unreachable:{exc!r}"
        OUT.write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(json.dumps(report, indent=2))
        return

    from experiments.run_phase4b_fresh_integration import main as run_4b

    sys.argv = []
    try:
        run_4b()
        phase4b = json.loads((ROOT / "experiments" / "output" / "phase4b_fresh_integration.json").read_text())
        report = {
            "status": "succeeded",
            "workflow": "phase4b_fresh_integration",
            "duplicate_prevented": phase4b.get("duplicate_ingestion") is not True,
            "async_job": phase4b.get("async_job_note"),
            "draft_bill_created": phase4b.get("draft_bill_id") is not None,
            "evidence_path": "experiments/output/phase4b_fresh_integration.json",
        }
    except Exception as exc:  # noqa: BLE001
        report = {"status": "failed", "error": repr(exc)}
    OUT.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()