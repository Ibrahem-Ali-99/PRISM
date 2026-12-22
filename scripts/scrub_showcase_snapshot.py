"""Scrub recorded showcase fixture for public static hosting."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SNAPSHOT = ROOT / "apps" / "web" / "public" / "showcase" / "fixtures" / "snapshot.json"
MANIFEST = ROOT / "apps" / "web" / "public" / "showcase" / "fixtures" / "manifest.json"

EMAIL_RE = re.compile(r"admin@prism-demo\.example\.com", re.I)
TOKEN_RE = re.compile(r"eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+")


def _walk(obj: object) -> object:
    if isinstance(obj, dict):
        return {k: _walk(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_walk(v) for v in obj]
    if isinstance(obj, str):
        out = EMAIL_RE.sub("portfolio-demo@example.com", obj)
        out = TOKEN_RE.sub("REDACTED_SHOWCASE_TOKEN", out)
        out = out.replace("ChangeMe123!", "")
        if re.match(r"^[A-Za-z]:\\", out):
            name = Path(out).name
            if "manifest" in out.lower():
                out = f"benchmarks/{Path(out).parent.name}/{name}"
            else:
                out = name
        return out
    return obj


def _drop_superseded_benchmarks(responses: dict) -> None:
    """Phase 1-5 result panels are superseded; current results ship as benchmarks/phase9_validation.json."""
    for key in [k for k in responses if "/benchmarks/artifact/" in k]:
        del responses[key]
    lab = responses.get("GET /api/v1/benchmarks/lab")
    if lab:
        lab["body"] = {"artifacts_available": {}, "summaries": {}}


def main() -> None:
    if not SNAPSHOT.is_file():
        print("missing_snapshot", file=sys.stderr)
        raise SystemExit(1)
    raw = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    raw["label"] = "PRISM recorded portfolio demonstration (synthetic data only)"
    session = raw.get("session") or {}
    session["email"] = "portfolio-demo@example.com"
    session["full_name"] = "Portfolio Demo"
    session["role"] = "admin"
    session.pop("id", None)
    session["tenant_id"] = "00000000-0000-0000-0000-000000000001"
    raw["session"] = session
    raw = _walk(raw)
    st = raw.get("responses", {}).get("GET /api/v1/integrations/status", {}).get("body")
    if isinstance(st, dict) and isinstance(st.get("odoo"), dict):
        st["odoo"]["integration_user"] = False
        st["odoo"]["error"] = None
    raw = _walk(raw)
    _drop_superseded_benchmarks(raw.get("responses", {}))
    if "responses" in raw:
        login = raw["responses"].get("POST /api/v1/auth/login")
        if login and isinstance(login.get("body"), dict):
            login["body"]["access_token"] = "showcase-static-session"
    SNAPSHOT.write_text(json.dumps(raw, indent=2), encoding="utf-8")
    import hashlib

    digest = hashlib.sha256(SNAPSHOT.read_bytes()).hexdigest()
    MANIFEST.write_text(
        json.dumps(
            {
                "snapshot_sha256": digest,
                "scrubbed_for_public": True,
                "note": "No live API, ERP writes, or real customer data.",
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(json.dumps({"scrubbed": str(SNAPSHOT), "sha256": digest}, indent=2))


if __name__ == "__main__":
    main()