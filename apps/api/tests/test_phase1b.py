import io
import uuid

from fastapi.testclient import TestClient
from prism_api.db import SessionLocal
from prism_api.main import app
from prism_api.models import Document, Tenant, User, UserRole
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


def test_tenant_isolation_on_documents() -> None:
    _, user_a, pass_a = _create_tenant_user(f"a-{uuid.uuid4().hex}@example.com")
    _, user_b, pass_b = _create_tenant_user(f"b-{uuid.uuid4().hex}@example.com")
    token_a = _login(user_a.email, pass_a)
    token_b = _login(user_b.email, pass_b)

    upload = client.post(
        "/api/v1/documents/upload",
        headers={"Authorization": f"Bearer {token_a}"},
        files={"file": ("secret.txt", io.BytesIO(b"tenant-a-secret"), "text/plain")},
    )
    assert upload.status_code == 200
    doc_id = upload.json()["id"]

    blocked = client.get(f"/api/v1/documents/{doc_id}", headers={"Authorization": f"Bearer {token_b}"})
    assert blocked.status_code == 404


def test_duplicate_detection_per_tenant() -> None:
    _, user, password = _create_tenant_user(f"dup-{uuid.uuid4().hex}@example.com")
    token = _login(user.email, password)
    payload = io.BytesIO(b"same-content")

    first = client.post(
        "/api/v1/documents/upload",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("a.txt", payload, "text/plain")},
    )
    assert first.status_code == 200

    second = client.post(
        "/api/v1/documents/upload",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("b.txt", io.BytesIO(b"same-content"), "text/plain")},
    )
    assert second.status_code == 200
    body = second.json()
    assert body["id"] == first.json()["id"]
    assert body["duplicate_ingestion"] is True


def test_integration_role_cannot_access_metrics() -> None:
    _, user, password = _create_tenant_user(
        f"int-{uuid.uuid4().hex}@example.com", role=UserRole.INTEGRATION
    )
    token = _login(user.email, password)
    response = client.get("/api/v1/metrics/overview", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 403


def test_metrics_reflect_database_counts() -> None:
    _, user, password = _create_tenant_user(f"metrics-{uuid.uuid4().hex}@example.com")
    token = _login(user.email, password)
    before = client.get("/api/v1/metrics/overview", headers={"Authorization": f"Bearer {token}"})
    assert before.status_code == 200
    total_before = before.json()["documents_total"]

    client.post(
        "/api/v1/documents/upload",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("m.txt", io.BytesIO(b"metrics-doc"), "text/plain")},
    )
    after = client.get("/api/v1/metrics/overview", headers={"Authorization": f"Bearer {token}"})
    assert after.json()["documents_total"] >= total_before + 1

    db = SessionLocal()
    count = db.scalar(select(func.count()).select_from(Document).where(Document.tenant_id == user.tenant_id))
    db.close()
    assert (count or 0) >= 1