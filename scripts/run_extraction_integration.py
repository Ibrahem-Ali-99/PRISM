"""Upload synthetic PDF and run extraction worker synchronously (local smoke)."""

from __future__ import annotations

import io
from pathlib import Path

from fastapi.testclient import TestClient
from prism_api.db import SessionLocal
from prism_api.main import app
from prism_api.models import ProcessingJob, User
from prism_workers.tasks import process_document

ROOT = Path(__file__).resolve().parents[1]
PDF = ROOT / "benchmarks" / "samples" / "synthetic_invoice_text.pdf"

client = TestClient(app)
db = SessionLocal()
user = db.query(User).filter_by(email="admin@prism-demo.example.com").first()
db.close()
if not user:
    raise SystemExit("seed_dev required")

login = client.post(
    "/api/v1/auth/login",
    json={"email": user.email, "password": "ChangeMe123!"},
)
token = login.json()["access_token"]
headers = {"Authorization": f"Bearer {token}"}
up = client.post(
    "/api/v1/documents/upload",
    headers=headers,
    files={"file": ("integration_invoice.pdf", io.BytesIO(PDF.read_bytes()), "application/pdf")},
)
body = up.json()
print("upload", body["id"], "duplicate", body.get("duplicate_ingestion"))
if body.get("duplicate_ingestion"):
    doc_id = body["id"]
else:
    doc_id = body["id"]
    db = SessionLocal()
    job = (
        db.query(ProcessingJob)
        .filter_by(document_id=doc_id)
        .order_by(ProcessingJob.created_at.desc())
        .first()
    )
    db.close()
    assert job
    process_document(str(job.id))

got = client.get(f"/api/v1/documents/{doc_id}", headers=headers)
payload = got.json().get("review_payload") or {}
print(
    {
        "status": got.json()["status"],
        "method": payload.get("extraction_method"),
        "vendor": (payload.get("fields") or {}).get("vendor"),
        "needs_review": payload.get("needs_review"),
    }
)