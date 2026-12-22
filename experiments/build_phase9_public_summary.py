"""Write the public validation summary from measured artifacts only."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "docs" / "evidence" / "validation"
TARGET = ROOT / "apps" / "web" / "public" / "benchmarks" / "phase9_validation.json"


def _load(name: str) -> dict:
    return json.loads((OUTPUT / name).read_text(encoding="utf-8"))


def _cohort(name: str, label: str) -> dict:
    data = _load(f"{name}_evaluation.json")
    keep = [
        "documents", "digital_pdf", "scan_png", "automation_valid_digital", "automation_overall",
        "manual_review_overall", "incorrect_automatic_readiness", "invalid_invoices_held_for_review",
        "reconciliation_critical_false_pass", "latency_ms", "errors",
    ]
    return {"label": label, **{key: data[key] for key in keep}}


def _ratio(value: dict) -> str:
    return f"{value['rate'] * 100:.1f}% ({value['numerator']}/{value['denominator']})"


def _corrected_claims() -> list[dict]:
    """Phase 5D familiar-template claims, re-measured on the published and the corrective-release code."""
    before, after = _load("remeasure_published.json"), _load("remeasure_release_final.json")

    def row(claim: str, published: str, pick) -> dict:
        return {"claim": claim, "published": published, "published_code": pick(before), "release_code": pick(after)}

    ready = "readiness_phase5d"
    extraction = "extraction_phase5d_final"
    return [
        row("Automation, all documents", "70.4%", lambda d: _ratio(d[ready]["automation_all"])),
        row("Automation, eligible invoices", "66.0% of 97", lambda d: _ratio(d[ready]["automation_eligible_invoices"])),
        row("Incorrect auto-ready, header fields only", "0 of 297",
            lambda d: str(d[ready]["incorrect_auto_ready_header_fields_only"])),
        row("Incorrect auto-ready, including line items", "not measured",
            lambda d: f"{d[ready]['incorrect_auto_ready_strict']['numerator']}/"
            f"{d[ready]['incorrect_auto_ready_strict']['denominator']}"),
        row("Digital PDF critical-field F1 (n=40)", "0.952",
            lambda d: f"{d[extraction]['digital_pdf']['critical_field_f1']:.3f}"),
        row("Digital PDF line-item F1 (n=40)", "not published",
            lambda d: f"{d[extraction]['digital_pdf']['line_cell_f1']:.3f}"),
        row("Scan critical-field F1 (n=40)", "0.575",
            lambda d: f"{d[extraction]['synthetic_scan_png']['critical_field_f1']:.3f}"),
        row("Reconciliation engine, held-out structured cases", "26/26",
            lambda d: f"{d['reconciliation_phase3b']['held_out']['decision_accuracy']['numerator']}/26"),
    ]


def main() -> None:
    sprint = _load("phase8_sprint_before_after.json")
    summary = {
        "data": "Synthetic documents only. No customer production data.",
        "release_status": "Not ready as general invoice automation: extraction does not generalize to unseen layouts.",
        "known_defect": {
            "summary": "Present in the published release, fixed in the corrective release: reconciliation passed "
            "invoices with no, partial or misread lines, and the API dropped extracted line quantities. The table "
            "shows the code before the fix.",
            "present_in_published_release": True,
        },
        "corrected_claims": _corrected_claims(),
        "post_fix_regression": {
            "note": "Corrective-release code re-scored on already seen cohorts. Not independent evidence.",
            "cohorts": [
                _cohort("phase9_fresh_post_fix_final", "A: new suppliers, familiar templates"),
                _cohort("phase9_diverse_post_fix_final", "B: unseen layouts, identifiers and tables"),
                _cohort("phase8_independent_post_fix_final", "Optimization cohort"),
            ],
        },
        "independent_frozen": [
            _cohort("phase9_fresh", "A: new suppliers, familiar templates"),
            _cohort("phase9_diverse", "B: unseen layouts, identifiers and tables"),
        ],
        "optimization_cohort": {
            "note": "Used to develop the fix it measures; not independent. The fix repairs how the synthetic "
            "generator rendered tab characters.",
            "results": sprint,
        },
        "historical_published": {
            "note": "Phase 5D panels are superseded by corrected_claims.",
            "source_files": ["phase5d_readiness.json", "phase5d_sealed.json"],
        },
    }
    TARGET.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {TARGET.relative_to(ROOT).as_posix()}")


if __name__ == "__main__":
    main()
