"""Record API responses for static portfolio showcase (synthetic demo tenant)."""

from __future__ import annotations

import json
import sys
from datetime import UTC, datetime
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "apps" / "web" / "public" / "showcase" / "fixtures" / "snapshot.json"
API = "http://127.0.0.1:8000"
EMAIL = "admin@prism-demo.example.com"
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

        for artifact_key in ("phase5d_readiness", "phase5d_sealed"):
            record("GET", f"/api/v1/benchmarks/artifact/{artifact_key}")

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
            "/api/v1/benchmarks/lab",
            "/health/operations",
        ):
            record("GET", path)

        docs = client.get("/api/v1/documents").json()
        for item in (docs.get("items") or [])[:8]:
            did = item["id"]
            record("GET", f"/api/v1/documents/{did}")
            record("GET", f"/api/v1/reconciliation/documents/{did}/workspace")

    exp = ROOT / "experiments" / "output"
    for artifact, route_key in (
        ("phase5d_readiness_evaluation.json", "phase5d_readiness"),
        ("phase5d_sealed_evaluation.json", "phase5d_sealed"),
        ("phase4b_fresh_integration.json", "phase4b_fresh_integration"),
    ):
        path = exp / artifact
        if path.is_file():
            lab = responses.get(_key("GET", "/api/v1/benchmarks/lab"), {}).get("body") or {}
            if isinstance(lab, dict):
                av = lab.setdefault("artifacts_available", {})
                summ = lab.setdefault("summaries", {})
                av[route_key] = True
                summ[route_key] = json.loads(path.read_text(encoding="utf-8"))

    payload = {
        "recorded_at": datetime.now(UTC).isoformat(),
        "label": "PRISM synthetic industrial demo (recorded)",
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