"""End-to-end workflow via live API + Celery worker (synthetic invoice PDF)."""

from __future__ import annotations

import json
import time
import uuid
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
SAMPLE_PDF = ROOT / "benchmarks" / "suite" / "development" / "family_00" / "invoice_00_00.pdf"
OUT = ROOT / "experiments" / "output" / "phase7b_e2e_workflow.json"
API = "http://127.0.0.1:8000"


def main() -> None:
    report: dict = {"api_base": API, "steps": []}
    try:
        health = httpx.get(f"{API}/health", timeout=5.0)
        report["health_status"] = health.status_code
    except Exception as exc:  # noqa: BLE001
        report["error"] = f"api_unreachable:{exc!r}"
        OUT.write_text(json.dumps(report, indent=2), encoding="utf-8")
        raise SystemExit(report["error"])

    email = f"phase7b-{uuid.uuid4().hex[:8]}@prism.local"
    password = "Phase7bTestPass!"
    reg = httpx.post(
        f"{API}/api/v1/auth/register",
        json={"email": email, "password": password, "full_name": "Phase7B E2E", "tenant_name": f"T-{uuid.uuid4().hex[:6]}"},
        timeout=30.0,
    )
    report["steps"].append({"register": reg.status_code})
    if reg.status_code not in {200, 201}:
        login = httpx.post(f"{API}/api/v1/auth/login", json={"email": "admin@localhost", "password": "admin_dev_only"}, timeout=10.0)
        if login.status_code != 200:
            report["auth_failed"] = reg.text
            OUT.write_text(json.dumps(report, indent=2), encoding="utf-8")
            raise SystemExit("auth_failed")
        token = login.json()["access_token"]
    else:
        token = reg.json().get("access_token") or httpx.post(
            f"{API}/api/v1/auth/login", json={"email": email, "password": password}, timeout=10.0
        ).json()["access_token"]

    headers = {"Authorization": f"Bearer {token}"}
    with SAMPLE_PDF.open("rb") as fh:
        upload = httpx.post(
            f"{API}/api/v1/documents/upload",
            headers=headers,
            files={"file": ("phase7b_invoice.pdf", fh, "application/pdf")},
            timeout=60.0,
        )
    report["steps"].append({"upload": upload.status_code, "body": upload.json() if upload.status_code == 200 else upload.text[:500]})
    if upload.status_code != 200:
        OUT.write_text(json.dumps(report, indent=2), encoding="utf-8")
        raise SystemExit("upload_failed")

    doc_id = upload.json()["id"]
    job_id = upload.json().get("job_id")
    deadline = time.time() + 120
    final = None
    while time.time() < deadline:
        doc = httpx.get(f"{API}/api/v1/documents/{doc_id}", headers=headers, timeout=15.0)
        if doc.status_code == 200:
            body = doc.json()
            status = body.get("processing_status") or body.get("status")
            if status in {"completed", "failed", "ready"} or body.get("latest_extraction"):
                final = body
                break
        time.sleep(2)
    report["document"] = {
        "id": doc_id,
        "job_id": job_id,
        "final_status": (final or {}).get("processing_status"),
        "approval_readiness": ((final or {}).get("review_payload") or {}).get("approval_readiness"),
        "validation_errors": ((final or {}).get("review_payload") or {}).get("validation_errors"),
    }

    ext_id = None
    if final and final.get("latest_extraction"):
        ext_id = final["latest_extraction"].get("id")
    report["erp_note"] = "Odoo draft bill requires approved reconciliation — record readiness only unless approval API succeeds."

    OUT.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()