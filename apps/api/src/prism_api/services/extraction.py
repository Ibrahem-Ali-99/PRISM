from __future__ import annotations

from uuid import UUID

from prism_api.models import Document, DocumentExtraction
from sqlalchemy import func, select
from sqlalchemy.orm import Session


def next_extraction_version(db: Session, document_id: UUID) -> int:
    current = db.scalar(
        select(func.max(DocumentExtraction.version)).where(DocumentExtraction.document_id == document_id)
    )
    return int(current or 0) + 1


def persist_extraction(
    db: Session,
    *,
    document: Document,
    payload: dict,
    extraction_method: str,
) -> DocumentExtraction:
    version = next_extraction_version(db, document.id)
    history = [
        {"version": row.version, "method": row.extraction_method, "created_at": row.created_at.isoformat()}
        for row in db.scalars(
            select(DocumentExtraction)
            .where(DocumentExtraction.document_id == document.id)
            .order_by(DocumentExtraction.version)
        )
    ]
    payload = {**payload, "extraction_version": version, "history": history}
    row = DocumentExtraction(
        tenant_id=document.tenant_id,
        document_id=document.id,
        version=version,
        extraction_method=extraction_method,
        payload=payload,
    )
    db.add(row)
    document.review_payload = payload
    try:
        from prism_api.services.reconciliation import invalidate_reconciliation_for_document

        invalidate_reconciliation_for_document(db, document.id, document.tenant_id)
        from prism_api.services.approval_invalidation import invalidate_approvals_for_document

        invalidate_approvals_for_document(db, document.id, document.tenant_id)
    except Exception:  # noqa: BLE001
        pass
    return row