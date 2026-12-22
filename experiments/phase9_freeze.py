"""Record hashes of the frozen implementation. `--check` verifies nothing changed since."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "experiments" / "phase9_freeze_record.json"
PATTERNS = [
    "apps/intelligence/src/**/*.py",
    "apps/api/src/**/*.py",
    "apps/workers/src/**/*.py",
    "experiments/benchmark_eval.py",
    "experiments/phase8_production_reconcile.py",
    "experiments/prism_optimized_production_frozen.json",
]


def _hashes() -> dict[str, str]:
    files = sorted({p for pattern in PATTERNS for p in ROOT.glob(pattern) if p.is_file()})
    return {p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in files}


def main() -> None:
    current = _hashes()
    if "--check" in sys.argv:
        frozen = json.loads(OUT.read_text(encoding="utf-8"))["files"]
        changed = sorted(k for k in frozen.keys() | current.keys() if frozen.get(k) != current.get(k))
        print(f"files={len(current)} changed_since_freeze={changed}")
        raise SystemExit(1 if changed else 0)
    if OUT.exists():
        raise SystemExit(f"{OUT.name} already exists; refusing to overwrite the freeze record.")
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    combined = hashlib.sha256(json.dumps(current, sort_keys=True).encode()).hexdigest()
    OUT.write_text(
        json.dumps(
            {
                "frozen_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "git_head": head,
                "working_tree": "uncommitted changes; file hashes below are authoritative",
                "combined_sha256": combined,
                "files": current,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"froze {len(current)} files, combined={combined[:16]}")


if __name__ == "__main__":
    main()
