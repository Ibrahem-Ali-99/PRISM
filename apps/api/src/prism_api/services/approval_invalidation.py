from __future__ import annotations

import logging
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from prism_api.db import SessionLocal
from prism_api.models import SupplierInvoice
from prism_api.services.approval import invalidate_approvals_for_invoice
from prism_api.services.reconciliation import invalidate_reconciliation_for_document

logger = logging.getLogger(__name__)


class ApprovalRevocationFailed(RuntimeError):
    """A document change was abandoned because its reconciliation or approval could not be revoked."""


def revoke_for_document_change(db: Session, document_id: UUID, tenant_id: UUID) -> None:
    """Call before committing a change to a document's data.

    On failure the change is rolled back and the approval is revoked in a new transaction,
    so a failed change cannot leave an approval that can still be sent.
    """
    try:
        invalidate_reconciliation_for_document(db, document_id, tenant_id)
        invalidate_approvals_for_document(db, document_id, tenant_id)
        db.flush()
    except Exception as exc:
        logger.exception("approval_revocation_failed document_id=%s tenant_id=%s", document_id, tenant_id)
        db.rollback()  # releases the locks the fresh transaction needs
        try:
            with SessionLocal() as fresh:
                invalidate_approvals_for_document(fresh, document_id, tenant_id)
                fresh.commit()
        except Exception:  # noqa: BLE001
            logger.exception("approval_may_still_be_usable document_id=%s tenant_id=%s", document_id, tenant_id)
        raise ApprovalRevocationFailed("approval_revocation_failed") from exc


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