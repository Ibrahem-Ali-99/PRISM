"""Record API responses for the static preview from a workspace built by build_showcase_cases.py."""

from __future__ import annotations

import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "apps" / "web" / "public" / "showcase" / "fixtures" / "snapshot.json"
API = os.environ.get("PRISM_API", "http://127.0.0.1:8597")
EMAIL = "sarah.mitchell@northfield.example.com"
PASSWORD = "ChangeMe123!"


def _key(method: str, path: str) -> str:
    return f"{method.upper()} {path.split('?')[0]}"


def main() -> None:
    responses: dict[str, dict] = {}
    with httpx.Client(base_url=API, timeout=60.0) as client:
        login = client.post("/api/v1/auth/login", json={"email": EMAIL, "password": PASSWORD})
        login.raise_for_status()
        token = login.json()["access_token"]
        client.headers["Authorization"] = f"Bearer {token}"

        session = client.get("/api/v1/auth/me").json()

        def record(method: str, path: str) -> None:
            r = client.request(method, path)
            body: object
            try:
                body = r.json()
            except Exception:  # noqa: BLE001
                body = {"raw": r.text[:500]}
            responses[_key(method, path)] = {"status": r.status_code, "body": body}

        for path in (
            "/api/v1/metrics/overview",
            "/api/v1/documents",
            "/api/v1/audit",
            "/api/v1/catalog/suppliers",
            "/api/v1/catalog/products",
            "/api/v1/exceptions",
            "/api/v1/integrations/status",
            "/api/v1/integrations/erp-operations",
            "/api/v1/approvals",
            "/api/v1/catalog/sync/runs",
            "/health/operations",
        ):
            record("GET", path)

        docs = client.get("/api/v1/documents").json()
        for item in docs["items"]:
            did = item["id"]
            record("GET", f"/api/v1/documents/{did}")
            record("GET", f"/api/v1/documents/{did}/extractions")
            record("GET", f"/api/v1/reconciliation/documents/{did}/workspace")

    payload = {
        "captured_at": datetime.now(UTC).isoformat(),
        "label": "PRISM sample workspace",
        "session": session,
        "responses": responses,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    import subprocess

    subprocess.run([sys.executable, str(ROOT / "scripts" / "scrub_showcase_snapshot.py")], check=True)
    print(json.dumps({"wrote": str(OUT), "keys": len(responses)}, indent=2))


if __name__ == "__main__":
    try:
        main()
    except httpx.HTTPError as exc:
        print(f"record_failed: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc