"""Export representative predictions for Phase 2B report."""

from __future__ import annotations

import json
from pathlib import Path

from prism_intelligence.pipeline import run_hybrid_extraction

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "benchmarks" / "suite" / "manifest.json"
OUT = Path(__file__).resolve().parent / "output" / "phase2b_prediction_samples.json"


def main() -> None:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    dev = [d for d in manifest["documents"] if d["split"] == "development"]
    picks = [dev[0], dev[1], dev[3]]
    samples = []
    for entry in picks:
        path = ROOT / "benchmarks" / "suite" / entry["path"]
        rep = run_hybrid_extraction(path)
        pred = rep.to_review_payload(extraction_version=1)
        samples.append(
            {
                "path": entry["path"],
                "truth": entry["ground_truth"],
                "prediction": {
                    "document_type": pred.get("document_type"),
                    "fields": {k: v.get("value") for k, v in (pred.get("fields") or {}).items()},
                    "line_items": pred.get("line_items"),
                    "needs_review": pred.get("needs_review"),
                    "routing_log": (pred.get("processing") or {}).get("routing_log"),
                },
            }
        )
    OUT.write_text(json.dumps(samples, indent=2), encoding="utf-8")
    print(f"Wrote {OUT}")


if __name__ == "__main__":
    main()