"""Seed Phase 6 synthetic industrial procurement workspace (clearly labeled demo data)."""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import UTC, datetime
from pathlib import Path

from prism_api.config import settings
from prism_api.db import SessionLocal
from prism_api.models import Document, DocumentStatus, Tenant, User

ROOT = Path(__file__).resolve().parents[1]
SYNTHETIC = "[SYNTHETIC DEMO]"
SAMPLE_PDF = ROOT / "benchmarks" / "samples" / "synthetic_invoice_text.pdf"


def write_demo_bytes(dest: Path, filename: str) -> None:
    if "invoice_matched_ready" in filename and SAMPLE_PDF.is_file():
        dest.write_bytes(SAMPLE_PDF.read_bytes())
    else:
        dest.write_bytes(b"%PDF-1.4\n%" + filename.encode())

SCENARIOS = [
    {
        "filename": f"{SYNTHETIC} invoice_matched_ready.pdf",
        "status": DocumentStatus.READY,
        "type": "invoice",
        "fields": {
            "vendor": {"value": "Northwind Bearings GmbH", "confidence": 0.94, "confidence_basis": "deterministic_text_match"},
            "invoice_number": {"value": "NW-INV-88421", "confidence": 0.96, "confidence_basis": "deterministic_text_match"},
            "document_date": {"value": "2026-01-10", "confidence": 0.9, "confidence_basis": "deterministic_text_match"},
            "subtotal": {"value": "4556.00", "confidence": 0.93, "confidence_basis": "deterministic_text_match"},
            "tax": {"value": "364.48", "confidence": 0.91, "confidence_basis": "deterministic_text_match"},
            "total_due": {"value": "4920.48", "confidence": 0.95, "confidence_basis": "deterministic_text_match"},
        },
        "needs_review": False,
        "line_items": [
            {"sku": "NW-4420", "description": "Precision bearing assembly", "qty": 12, "unit_price": 350.0},
            {"sku": "NW-1190", "description": "Hydraulic seal kit", "qty": 4, "unit_price": 89.0},
        ],
        "entity_matching": {
            "supplier": {
                "status": "confident",
                "auto_matched": True,
                "confidence": 0.97,
                "selected_display": "Northwind Bearings GmbH",
                "explanation": "Exact supplier alias match",
            },
            "line_items": [
                {"line_index": 0, "status": "confident", "selected_display": "[NW-4420] Precision bearing"},
                {"line_index": 1, "status": "ambiguous", "selected_display": "Unmatched"},
            ],
        },
    },
    {
        "filename": f"{SYNTHETIC} invoice_price_variance.pdf",
        "status": DocumentStatus.READY,
        "type": "invoice",
        "fields": {
            "vendor": {"value": "Acme Supplies LLC", "confidence": 0.88, "confidence_basis": "deterministic_text_match"},
            "invoice_number": {"value": "INV-VAR-102", "confidence": 0.9, "confidence_basis": "deterministic_text_match"},
            "subtotal": {"value": "165.00", "confidence": 0.85, "confidence_basis": "deterministic_text_match"},
            "tax": {"value": "13.20", "confidence": 0.85, "confidence_basis": "deterministic_text_match"},
            "total_due": {"value": "178.20", "confidence": 0.85, "confidence_basis": "deterministic_text_match"},
        },
        "needs_review": True,
        "line_items": [
            {"sku": "WIDGET-A", "description": "Widget A", "qty": 10, "unit_price": 12.5},
            {"sku": "WIDGET-B", "description": "Widget B", "qty": 5, "unit_price": 8.0},
        ],
    },
    {
        "filename": f"{SYNTHETIC} scan_review_required.png",
        "status": DocumentStatus.READY,
        "type": "invoice",
        "fields": {
            "vendor": {"value": "Harborline Maritime", "confidence": 0.62, "confidence_basis": "deterministic_text_match"},
            "invoice_number": {"value": "HM-??-441", "confidence": 0.58, "confidence_basis": "deterministic_text_match"},
            "total_due": {"value": "890.00", "confidence": 0.6, "confidence_basis": "deterministic_text_match"},
        },
        "needs_review": True,
        "processing": {"scan_source": True, "primary_method": "hybrid"},
        "readiness_reasons": ["scan_default_review_required"],
    },
    {
        "filename": f"{SYNTHETIC} duplicate_blocked.pdf",
        "status": DocumentStatus.DUPLICATE,
        "type": "invoice",
        "fields": {},
        "needs_review": False,
    },
]


def main() -> None:
    db = SessionLocal()
    tenant = db.query(Tenant).filter_by(name="Prism Demo Corp").one_or_none()
    if not tenant:
        raise SystemExit("Run scripts/seed_dev.py first")
    admin = db.query(User).filter_by(email="admin@prism-demo.example.com", tenant_id=tenant.id).one()
    settings.storage_root.mkdir(parents=True, exist_ok=True)
    tenant_dir = settings.storage_root / str(tenant.id)
    tenant_dir.mkdir(parents=True, exist_ok=True)
    created: list[str] = []
    for spec in SCENARIOS:
        digest = hashlib.sha256(json.dumps(spec, sort_keys=True).encode()).hexdigest()
        existing = (
            db.query(Document)
            .filter_by(tenant_id=tenant.id, filename=spec["filename"])
            .one_or_none()
        )
        if existing:
            if "invoice_matched_ready" in spec["filename"]:
                dest = settings.storage_root / existing.storage_path
                dest.parent.mkdir(parents=True, exist_ok=True)
                write_demo_bytes(dest, spec["filename"])
                existing.byte_size = dest.stat().st_size
                existing.content_type = "application/pdf"
            existing.review_payload = {
                **(existing.review_payload or {}),
                "source": "phase6_synthetic_demo",
                "disclaimer": f"{SYNTHETIC} Portfolio demonstration document — not customer data.",
                "document_type": spec["type"],
                "fields": spec.get("fields", {}),
                "line_items": spec.get("line_items", []),
                "entity_matching": spec.get("entity_matching"),
                "needs_review": spec.get("needs_review", False),
                "validation_errors": spec.get("validation_errors", []),
                "processing": spec.get("processing"),
                "approval_readiness": {
                    "requires_human_intervention": spec.get("needs_review", False),
                    "reasons": spec.get("readiness_reasons", []),
                },
                "seeded_at": datetime.now(UTC).isoformat(),
            }
            db.add(existing)
            created.append(f"updated:{spec['filename']}")
            continue
        doc_id = uuid.uuid4()
        dest = tenant_dir / f"{doc_id}.bin"
        write_demo_bytes(dest, spec["filename"])
        row = Document(
            id=doc_id,
            tenant_id=tenant.id,
            uploaded_by=admin.id,
            filename=spec["filename"],
            content_type="application/pdf",
            content_sha256=digest,
            byte_size=dest.stat().st_size,
            storage_path=str(dest.relative_to(settings.storage_root)).replace("\\", "/"),
            status=spec["status"],
            is_sample=True,
            review_payload={
                "source": "phase6_synthetic_demo",
                "disclaimer": f"{SYNTHETIC} Portfolio demonstration document — not customer data.",
                "document_type": spec["type"],
                "fields": spec.get("fields", {}),
                "line_items": spec.get("line_items", []),
                "entity_matching": spec.get("entity_matching"),
                "needs_review": spec.get("needs_review", False),
                "validation_errors": spec.get("validation_errors", []),
                "processing": spec.get("processing"),
                "approval_readiness": {
                    "requires_human_intervention": spec.get("needs_review", False),
                    "reasons": spec.get("readiness_reasons", []),
                },
                "seeded_at": datetime.now(UTC).isoformat(),
            },
        )
        db.add(row)
        created.append(spec["filename"])
    db.commit()
    print(json.dumps({"created_documents": created, "tenant_id": str(tenant.id)}, indent=2))


if __name__ == "__main__":
    main()