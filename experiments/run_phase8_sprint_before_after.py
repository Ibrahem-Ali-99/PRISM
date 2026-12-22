"""Before/after on identical phase8 cohort: pre-sprint eval vs optimized sprint."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "experiments" / "output" / "phase8_sprint_before_after.json"
BEFORE = ROOT / "experiments" / "output" / "phase8_final_independent_evaluation.json"
OPT_FROZEN = ROOT / "experiments" / "phase8_optimized_frozen_config.json"
OPT_OUT = ROOT / "experiments" / "output" / "phase8_eval_optimized_sprint.json"


def _pick(blob: dict) -> dict:
    d = blob.get("digital_pdf", {})
    return {
        "critical_field_f1": d.get("critical_field_f1"),
        "line_cell_f1": d.get("line_cell_f1"),
        "valid_digital_automation": d.get("valid_invoice_automation"),
        "incorrect_auto_ready": blob.get("readiness", {}).get("incorrect_automatic_readiness"),
        "recon_false_pass": blob.get("readiness", {}).get("reconciliation_critical_false_pass"),
    }


def main() -> None:
    opt = json.loads((ROOT / "experiments" / "phase8_final_frozen_config.json").read_text(encoding="utf-8"))
    opt["frozen_at"] = "2026-12-22T15:10:00Z"
    opt["phase"] = "8_optimized_sprint"
    opt["note"] = "Pdfplumber tab-n delimiter normalize; P8 parsers; mandatory reconciliation"
    OPT_FROZEN.write_text(json.dumps(opt, indent=2), encoding="utf-8")

    # Phase 5D-style baseline config on same cohort (recon on, phase8 catalog, tab norm off)
    p5d = json.loads((ROOT / "experiments" / "phase5d_frozen_config.json").read_text(encoding="utf-8"))
    p5d["entity_matching"]["manifest_path"] = "benchmarks/phase8_independent/matching_manifest.json"
    p5d["calibration"]["requires_reconciliation_for_auto_ready"] = True
    p5d["dataset"] = {
        "manifest": "benchmarks/phase8_independent/manifest.json",
        "catalog": "benchmarks/phase8_independent/matching_manifest.json",
        "procurement": "benchmarks/phase8_independent/procurement_fixtures.json",
    }
    p5d_frozen = ROOT / "experiments" / "_phase8_sprint_p5d_baseline.json"
    p5d_frozen.write_text(json.dumps(p5d, indent=2), encoding="utf-8")

    eval_py = ROOT / "experiments" / "run_phase8_final_independent_eval.py"
    for frozen, tab, out in (
        ("_phase8_sprint_p5d_baseline.json", "0", "phase8_eval_baseline_p5d_style.json"),
        ("phase8_optimized_frozen_config.json", "1", "phase8_eval_optimized_sprint.json"),
    ):
        src = eval_py.read_text(encoding="utf-8")
        src = src.replace(
            'FROZEN_PATH = ROOT / "experiments" / "phase8_final_frozen_config.json"',
            f'FROZEN_PATH = ROOT / "experiments" / "{frozen}"',
        ).replace(
            'OUT = ROOT / "experiments" / "output" / "phase8_final_independent_evaluation.json"',
            f'OUT = ROOT / "experiments" / "output" / "{out}"',
        )
        tmp = ROOT / "experiments" / "_run_phase8_sprint_eval.py"
        tmp.write_text(src, encoding="utf-8")
        env = os.environ.copy()
        env["PRISM_EVAL_PHASE8_FINAL"] = "1"
        env["PRISM_PDFPLUMBER_TAB_NORM"] = tab
        subprocess.run([sys.executable, str(tmp)], check=True, cwd=str(ROOT), env=env)

    before_sprint = json.loads(BEFORE.read_text(encoding="utf-8"))
    p5d_blob = json.loads((ROOT / "experiments" / "output" / "phase8_eval_baseline_p5d_style.json").read_text())
    opt_blob = json.loads(OPT_OUT.read_text(encoding="utf-8"))
    payload = {
        "identical_cohort": "phase8_independent/200",
        "phase8_pre_sprint_frozen": _pick(before_sprint),
        "phase5d_style_baseline_tab_norm_off": _pick(p5d_blob),
        "phase8_optimized_sprint": _pick(opt_blob),
    }
    OUT.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(json.dumps(payload, indent=2))


if __name__ == "__main__":
    main()