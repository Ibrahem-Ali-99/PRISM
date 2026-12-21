"""Count readiness blockers for operationally eligible invoices (unnecessary manual review)."""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from experiments.benchmark_eval import load_production_matcher, readiness_outcome
from prism_intelligence.pipeline import run_hybrid_extraction

SUITE = ROOT / "benchmarks" / "suite"
MANIFEST = SUITE / "manifest.json"
FROZEN = ROOT / "experiments" / "phase5d_frozen_config.json"
OUT = ROOT / "experiments" / "output" / "phase5d_eligible_gap.json"


def main() -> None:
    frozen = json.loads(FROZEN.read_text(encoding="utf-8")) if FROZEN.is_file() else {}
    cal = frozen.get("calibration", {})
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    cohort = [d for d in manifest["documents"] if d["split"] in {"development", "calibration"}]
    matcher = load_production_matcher(frozen=frozen)
    reasons = Counter()
    paths: list[str] = []
    for entry in cohort:
        pred = run_hybrid_extraction(SUITE / entry["path"]).to_review_payload(extraction_version=1)
        truth = entry["ground_truth"]
        row = readiness_outcome(
            entry,
            truth,
            pred,
            matcher,
            min_conf=float(cal.get("min_critical_field_confidence", 0.75)),
            min_entity=float(cal.get("min_entity_auto_confidence", 0.92)),
            require_line_entity_matches=bool(cal.get("require_line_entity_matches_for_auto_ready", True)),
            require_reconciliation=bool(cal.get("requires_reconciliation_for_auto_ready", False)),
        )
        if row["bucket"] == "unnecessary_manual_review" and row["operationally_eligible"]:
            paths.append(row["path"])
            for r in row["readiness_reasons"]:
                reasons[r.split(":")[0] if ":" in r else r] += 1
    payload = {
        "n_unnecessary_eligible": len(paths),
        "reason_prefix_counts": dict(reasons.most_common()),
        "sample_paths": paths[:15],
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(json.dumps(payload, indent=2))


if __name__ == "__main__":
    main()