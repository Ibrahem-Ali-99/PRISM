import io
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed

from fastapi.testclient import TestClient
from prism_api.db import SessionLocal
from prism_api.main import app
from prism_api.models import DocumentFingerprint, DocumentIngestionEvent, Tenant, User, UserRole
from prism_api.security import hash_password
from sqlalchemy import func, select

client = TestClient(app)


def _create_tenant_user(email: str, role: UserRole = UserRole.ADMIN) -> tuple[Tenant, User, str]:
    db = SessionLocal()
    tenant = Tenant(name=f"Tenant-{uuid.uuid4().hex[:8]}")
    db.add(tenant)
    db.flush()
    password = "TestPass123!"
    user = User(
        tenant_id=tenant.id,
        email=email,
        full_name="Test User",
        role=role,
        password_hash=hash_password(password),
    )
    db.add(user)
    db.commit()
    db.refresh(tenant)
    db.refresh(user)
    db.close()
    return tenant, user, password


def _login(email: str, password: str) -> str:
    response = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200
    return response.json()["access_token"]


def test_duplicate_ingestion_returns_canonical_document() -> None:
    _, user, password = _create_tenant_user(f"dup2-{uuid.uuid4().hex}@example.com")
    token = _login(user.email, password)

    first = client.post(
        "/api/v1/documents/upload",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("a.txt", io.BytesIO(b"same-content-2a"), "text/plain")},
    )
    assert first.status_code == 200
    first_id = first.json()["id"]

    second = client.post(
        "/api/v1/documents/upload",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("b.txt", io.BytesIO(b"same-content-2a"), "text/plain")},
    )
    assert second.status_code == 200
    body = second.json()
    assert body["id"] == first_id
    assert body["duplicate_ingestion"] is True
    assert body.get("ingestion_event_id")

    db = SessionLocal()
    fp_count = db.scalar(
        select(func.count()).select_from(DocumentFingerprint).where(DocumentFingerprint.tenant_id == user.tenant_id)
    )
    events = db.scalar(
        select(func.count()).select_from(DocumentIngestionEvent).where(DocumentIngestionEvent.tenant_id == user.tenant_id)
    )
    db.close()
    assert fp_count == 1
    assert events == 1


def test_concurrent_duplicate_uploads() -> None:
    _, user, password = _create_tenant_user(f"conc-{uuid.uuid4().hex}@example.com")
    token = _login(user.email, password)
    payload = b"concurrent-dup-bytes"

    def upload_once(idx: int) -> dict:
        response = client.post(
            "/api/v1/documents/upload",
            headers={"Authorization": f"Bearer {token}"},
            files={"file": (f"f{idx}.txt", io.BytesIO(payload), "text/plain")},
        )
        assert response.status_code == 200
        return response.json()

    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(upload_once, range(6)))

    ids = {r["id"] for r in results}
    assert len(ids) == 1
    assert sum(1 for r in results if r.get("duplicate_ingestion")) == 5

    db = SessionLocal()
    fp_count = db.scalar(
        select(func.count()).select_from(DocumentFingerprint).where(DocumentFingerprint.tenant_id == user.tenant_id)
    )
    events = db.scalar(
        select(func.count()).select_from(DocumentIngestionEvent).where(DocumentIngestionEvent.tenant_id == user.tenant_id)
    )
    db.close()
    assert fp_count == 1
    assert events == 5


def test_cross_tenant_preview_blocked() -> None:
    _, user_a, pass_a = _create_tenant_user(f"ta-{uuid.uuid4().hex}@example.com")
    _, user_b, pass_b = _create_tenant_user(f"tb-{uuid.uuid4().hex}@example.com")
    token_a = _login(user_a.email, pass_a)
    token_b = _login(user_b.email, pass_b)

    upload = client.post(
        "/api/v1/documents/upload",
        headers={"Authorization": f"Bearer {token_a}"},
        files={"file": ("x.pdf", io.BytesIO(b"%PDF-1.4 minimal"), "application/pdf")},
    )
    doc_id = upload.json()["id"]
    blocked = client.get(
        f"/api/v1/documents/{doc_id}/preview",
        headers={"Authorization": f"Bearer {token_b}"},
    )
    assert blocked.status_code == 404


def test_extraction_versions_list_isolated() -> None:
    _, user_a, pass_a = _create_tenant_user(f"ver-a-{uuid.uuid4().hex}@example.com")
    _, user_b, pass_b = _create_tenant_user(f"ver-b-{uuid.uuid4().hex}@example.com")
    token_a = _login(user_a.email, pass_a)
    token_b = _login(user_b.email, pass_b)
    up = client.post(
        "/api/v1/documents/upload",
        headers={"Authorization": f"Bearer {token_a}"},
        files={"file": ("doc.txt", io.BytesIO(b"version-list"), "text/plain")},
    )
    doc_id = up.json()["id"]
    blocked = client.get(
        f"/api/v1/documents/{doc_id}/extractions",
        headers={"Authorization": f"Bearer {token_b}"},
    )
    assert blocked.status_code == 404


def test_hybrid_pipeline_on_sample_pdf() -> None:
    from pathlib import Path

    from prism_intelligence.pipeline import run_hybrid_extraction

    sample = Path(__file__).resolve().parents[3] / "benchmarks" / "samples" / "synthetic_invoice_text.pdf"
    if not sample.exists():
        return
    rep = run_hybrid_extraction(sample)
    assert rep.fields.get("vendor") and (rep.fields["vendor"].raw or rep.fields["vendor"].normalized)
    payload = rep.to_review_payload(extraction_version=1)
    assert payload["source"] == "extraction_pipeline"
    assert "vendor" in payload["fields"]