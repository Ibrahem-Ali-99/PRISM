"""Scrub recorded showcase fixture for public static hosting."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SNAPSHOT = ROOT / "apps" / "web" / "public" / "showcase" / "fixtures" / "snapshot.json"
MANIFEST = ROOT / "apps" / "web" / "public" / "showcase" / "fixtures" / "manifest.json"

TOKEN_RE = re.compile(r"eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+")


def _walk(obj: object) -> object:
    if isinstance(obj, dict):
        return {k: _walk(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_walk(v) for v in obj]
    if isinstance(obj, str):
        out = obj
        out = TOKEN_RE.sub("REDACTED_TOKEN", out)
        out = out.replace("ChangeMe123!", "")
        if re.match(r"^[A-Za-z]:\\", out):
            name = Path(out).name
            if "manifest" in out.lower():
                out = f"benchmarks/{Path(out).parent.name}/{name}"
            else:
                out = name
        return out
    return obj


def main() -> None:
    if not SNAPSHOT.is_file():
        print("missing_snapshot", file=sys.stderr)
        raise SystemExit(1)
    raw = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    session = raw.get("session") or {}
    session.pop("id", None)
    session.pop("tenant_id", None)
    raw["session"] = session
    raw = _walk(raw)
    SNAPSHOT.write_text(json.dumps(raw, indent=2), encoding="utf-8")
    import hashlib

    digest = hashlib.sha256(SNAPSHOT.read_bytes()).hexdigest()
    MANIFEST.write_text(
        json.dumps(
            {
                "snapshot_sha256": digest,
                "scrubbed_for_public": True,
                "note": "Sample data. No live API, ERP writes or customer data.",
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(json.dumps({"scrubbed": str(SNAPSHOT), "sha256": digest}, indent=2))


if __name__ == "__main__":
    main()