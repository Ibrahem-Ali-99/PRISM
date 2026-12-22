"""In-process production path: tenant DB → ProcessingJob → worker task → extraction + entity resolution."""

from __future__ import annotations

import hashlib
import json
import sys
import uuid
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps" / "api" / "src"))
sys.path.insert(0, str(ROOT / "apps" / "workers" / "src"))
sys.path.insert(0, str(ROOT))

from prism_api.config import settings
from prism_api.db import SessionLocal
from prism_api.models import (
    Document,
    DocumentFingerprint,
    DocumentStatus,
    JobStatus,
    ProcessingJob,
    Tenant,
    User,
    UserRole,
)
from prism_api.security import hash_password
from prism_api.services.documents import tenant_storage_dir
from prism_workers.tasks import process_document

SAMPLE = ROOT / "benchmarks" / "suite" / "development" / "family_01" / "invoice_01_00.pdf"
OUT = ROOT / "experiments" / "output" / "phase7b_e2e_inprocess.json"


def main() -> None:
    raw = SAMPLE.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    db = SessionLocal()
    tenant = Tenant(name=f"E2E-{uuid.uuid4().hex[:6]}")
    db.add(tenant)
    db.flush()
    user = User(
        tenant_id=tenant.id,
        email=f"e2e-{uuid.uuid4().hex[:8]}@prism.local",
        full_name="Phase7B E2E",
        role=UserRole.ADMIN,
        password_hash=hash_password("Phase7bPass!"),
    )
    db.add(user)
    db.flush()

    doc_id = uuid4()
    storage_dir = tenant_storage_dir(tenant.id)
    rel_path = storage_dir / f"{doc_id}_phase7b_invoice.pdf"
    rel_path.write_bytes(raw)

    document = Document(
        id=doc_id,
        tenant_id=tenant.id,
        uploaded_by=user.id,
        filename="phase7b_invoice.pdf",
        content_type="application/pdf",
        content_sha256=digest,
        byte_size=len(raw),
        storage_path=str(rel_path.relative_to(settings.storage_root)).replace("\\", "/"),
        status=DocumentStatus.QUEUED,
    )
    db.add(document)
    db.add(
        DocumentFingerprint(
            tenant_id=tenant.id,
            content_sha256=digest,
            document_id=document.id,
        )
    )
    job = ProcessingJob(tenant_id=tenant.id, document_id=document.id, status=JobStatus.PENDING)
    db.add(job)
    db.commit()
    db.refresh(document)
    db.refresh(job)

    result = process_document.apply(args=[str(job.id)]).get(timeout=300)
    db.refresh(document)
    db.refresh(job)

    payload = document.review_payload or {}
    report = {
        "worker_result": result,
        "job_status": job.status.value if hasattr(job.status, "value") else str(job.status),
        "document_id": str(document.id),
        "tenant_id": str(tenant.id),
        "document_status": document.status.value if hasattr(document.status, "value") else str(document.status),
        "approval_readiness": payload.get("approval_readiness"),
        "readiness_reasons": (payload.get("approval_readiness") or {}).get("reasons"),
        "validation_errors": payload.get("validation_errors"),
        "vendor": (payload.get("fields") or {}).get("vendor"),
        "entity_matching": payload.get("entity_matching"),
        "reconciliation_note": "Tenant has no seeded PO/GRN rows in this script — reconciliation not exercised.",
    }
    OUT.write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
    print(json.dumps(report, indent=2, default=str))
    db.close()


if __name__ == "__main__":
    main()