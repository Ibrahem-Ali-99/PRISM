"""Seed development tenant, users, and one labeled sample document."""

from __future__ import annotations

import shutil
import uuid
from pathlib import Path

from prism_api.config import settings
from prism_api.db import Base, SessionLocal, engine
from prism_api.models import Document, DocumentFingerprint, DocumentStatus, Tenant, User, UserRole
from prism_api.security import hash_password

ROOT = Path(__file__).resolve().parents[1]
SAMPLE_PDF = ROOT / "benchmarks" / "samples" / "synthetic_invoice_text.pdf"


def main() -> None:
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    tenant = db.query(Tenant).filter_by(name="Prism Demo Corp").one_or_none()
    if not tenant:
        tenant = Tenant(name="Prism Demo Corp")
        db.add(tenant)
        db.flush()

    users_spec = [
        ("admin@prism-demo.example.com", "Admin User", UserRole.ADMIN, "ChangeMe123!"),
        ("reviewer@prism-demo.example.com", "Review User", UserRole.REVIEWER, "ChangeMe123!"),
        ("integration@prism-demo.example.com", "Integration Bot", UserRole.INTEGRATION, "ChangeMe123!"),
    ]
    created_users: list[User] = []
    for email, name, role, password in users_spec:
        user = db.query(User).filter_by(email=email).one_or_none()
        if not user:
            user = User(
                email=email,
                full_name=name,
                role=role,
                tenant_id=tenant.id,
                password_hash=hash_password(password),
            )
            db.add(user)
            db.flush()
        created_users.append(user)

    admin = next(u for u in created_users if u.role == UserRole.ADMIN)
    sample_doc = (
        db.query(Document)
        .filter_by(tenant_id=tenant.id, filename="synthetic_invoice_text.pdf", is_sample=True)
        .one_or_none()
    )
    if not sample_doc and SAMPLE_PDF.exists():
        settings.storage_root.mkdir(parents=True, exist_ok=True)
        doc_id = uuid.uuid4()
        tenant_dir = settings.storage_root / str(tenant.id)
        tenant_dir.mkdir(parents=True, exist_ok=True)
        dest = tenant_dir / f"{doc_id}_synthetic_invoice_text.pdf"
        shutil.copy2(SAMPLE_PDF, dest)
        digest = __import__("hashlib").sha256(dest.read_bytes()).hexdigest()
        sample_doc = Document(
            id=doc_id,
            tenant_id=tenant.id,
            uploaded_by=admin.id,
            filename="synthetic_invoice_text.pdf",
            content_type="application/pdf",
            content_sha256=digest,
            byte_size=dest.stat().st_size,
            storage_path=str(dest.relative_to(settings.storage_root)),
            status=DocumentStatus.READY,
            is_sample=True,
            review_payload={
                "source": "sample_fixture",
                "disclaimer": "Illustrative UI data only — not produced by the extraction pipeline.",
                "fields": {
                    "vendor": {"value": "Acme Supplies LLC", "confidence": None},
                    "invoice_number": {"value": "INV-2026-0042", "confidence": None},
                    "po_reference": {"value": "PO-7781", "confidence": None},
                    "total_due": {"value": "178.20", "confidence": None},
                },
                "line_items": [
                    {"sku": "Widget A", "qty": 10, "unit_price": 12.5, "confidence": None},
                    {"sku": "Widget B", "qty": 5, "unit_price": 8.0, "confidence": None},
                ],
            },
        )
        db.add(sample_doc)
        db.flush()
        existing_fp = (
            db.query(DocumentFingerprint)
            .filter_by(tenant_id=tenant.id, content_sha256=digest)
            .one_or_none()
        )
        if not existing_fp:
            db.add(
                DocumentFingerprint(
                    tenant_id=tenant.id,
                    content_sha256=digest,
                    document_id=sample_doc.id,
                )
            )

    db.commit()
    print(
        {
            "tenant_id": str(tenant.id),
            "users": [u.email for u in created_users],
            "sample_document_id": str(sample_doc.id) if sample_doc else None,
        }
    )


if __name__ == "__main__":
    main()