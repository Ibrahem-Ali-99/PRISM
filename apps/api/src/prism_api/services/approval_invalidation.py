from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from prism_api.models import SupplierInvoice
from prism_api.services.approval import invalidate_approvals_for_invoice


def invalidate_approvals_for_document(db: Session, document_id: UUID, tenant_id: UUID) -> int:
    inv = db.scalar(
        select(SupplierInvoice).where(
            SupplierInvoice.document_id == document_id,
            SupplierInvoice.tenant_id == tenant_id,
        )
    )
    if not inv:
        return 0
    return invalidate_approvals_for_invoice(db, inv.id, tenant_id)