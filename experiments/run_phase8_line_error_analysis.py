"""Line-item error analysis on phase8 digital PDFs (compact/tabs/classic)."""

from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from prism_intelligence.evaluation import score_document, values_match, normalize_scalar, CELL_KEYS
from prism_intelligence.pipeline import run_hybrid_extraction

OUT = ROOT / "experiments" / "output" / "phase8_line_error_analysis.json"


def _style(doc_idx: int) -> str:
    return ["classic", "tabs", "compact"][doc_idx % 3]


def main() -> None:
    import os

    os.environ.setdefault("PRISM_PDFPLUMBER_TAB_NORM", "1")
    manifest = json.loads((ROOT / "benchmarks" / "phase8_independent" / "manifest.json").read_text())["documents"]
    digital = [d for d in manifest if d["format"] == "digital_pdf"]
    by_style: dict[str, dict] = defaultdict(lambda: {"docs": 0, "under_rows": 0, "cell_miss": Counter()})
    examples: list[dict] = []

    for entry in digital:
        idx = int(entry["path"].split("_")[-1].split(".")[0])
        style = _style(idx)
        by_style[style]["docs"] += 1
        rep = run_hybrid_extraction(ROOT / "benchmarks" / "phase8_independent" / entry["path"])
        pred = rep.to_review_payload(extraction_version=1)
        gt_rows = entry["ground_truth"].get("line_items") or []
        pr_rows = pred.get("line_items") or []
        if len(pr_rows) < len(gt_rows):
            by_style[style]["under_rows"] += 1
        sc = score_document(doc_id=entry["id"], pred=pred, truth=entry["ground_truth"], failed=False, latency_ms=1.0)
        if sc.line_rows_complete < len(gt_rows) and len(examples) < 8:
            examples.append({"path": entry["path"], "style": style, "gt_rows": len(gt_rows), "pred_rows": len(pr_rows)})
        for trow in gt_rows:
            for ck in CELL_KEYS:
                tv = normalize_scalar(ck, trow.get("qty" if ck == "qty" else ck))
                if not tv:
                    continue
                matched = any(
                    values_match(ck, normalize_scalar(ck, p.get("qty" if ck == "qty" else ck)), tv) for p in pr_rows
                )
                if not matched:
                    by_style[style]["cell_miss"][ck] += 1

    payload = {
        "by_table_style": {
            k: {**v, "cell_miss": dict(v["cell_miss"])} for k, v in by_style.items()
        },
        "examples_incomplete_rows": examples,
        "note": "Tab failures pre-sprint were pdfplumber 'n' delimiters; compact uses inline x@= format.",
    }
    OUT.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(json.dumps(payload, indent=2))


if __name__ == "__main__":
    main()