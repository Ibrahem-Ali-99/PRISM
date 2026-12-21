"""Tenant isolation for catalog APIs."""

from __future__ import annotations

import uuid

from fastapi.testclient import TestClient
from prism_api.db import SessionLocal
from prism_api.main import app
from prism_api.models import CatalogSupplier, Tenant, User, UserRole
from prism_api.security import hash_password

client = TestClient(app)


def _create_tenant_user(email: str) -> tuple[Tenant, User, str]:
    db = SessionLocal()
    tenant = Tenant(name=f"Tenant-{uuid.uuid4().hex[:8]}")
    db.add(tenant)
    db.flush()
    password = "TestPass123!"
    user = User(
        tenant_id=tenant.id,
        email=email,
        full_name="Test User",
        role=UserRole.ADMIN,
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


def test_cross_tenant_supplier_hidden() -> None:
    tenant_a, user_a, pass_a = _create_tenant_user(f"a-{uuid.uuid4().hex}@example.com")
    _tenant_b, user_b, pass_b = _create_tenant_user(f"b-{uuid.uuid4().hex}@example.com")
    db = SessionLocal()
    hidden = CatalogSupplier(
        tenant_id=tenant_a.id,
        name="Secret Supplier",
        normalized_name="secret supplier",
        erp_external_id="odoo:res.partner:999",
    )
    db.add(hidden)
    db.commit()
    db.refresh(hidden)
    db.close()
    token_a = _login(user_a.email, pass_a)
    token_b = _login(user_b.email, pass_b)
    ok = client.get(
        f"/api/v1/catalog/suppliers/{hidden.id}",
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert ok.status_code == 200
    blocked = client.get(
        f"/api/v1/catalog/suppliers/{hidden.id}",
        headers={"Authorization": f"Bearer {token_b}"},
    )
    assert blocked.status_code == 404