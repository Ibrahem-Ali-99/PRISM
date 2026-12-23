from __future__ import annotations

import logging
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from prism_api.db import SessionLocal
from prism_api.models import (
    ApprovalAuditEvent,
    Document,
    ErpSyncOperation,
    ErpSyncOperationStatus,
    SupplierInvoice,
)
from prism_api.services.approval import invalidate_approvals_for_invoice
from prism_api.services.reconciliation import invalidate_reconciliation_for_document

logger = logging.getLogger(__name__)


class ApprovalRevocationFailed(RuntimeError):
    """A document change was abandoned because its reconciliation or approval could not be revoked."""


def revoke_for_document_change(
    db: Session, document_id: UUID, tenant_id: UUID, *, changed: bool = True, actor_user_id: UUID | None = None
) -> None:
    """Call before committing a change to a document's data.

    On failure the change is rolled back and the approval is revoked in a new transaction,
    so a failed change cannot leave an approval that can still be sent. `changed` is False
    when a re-run produced the same data.
    """
    try:
        invalidate_reconciliation_for_document(db, document_id, tenant_id)
        invalidate_approvals_for_document(db, document_id, tenant_id, actor_user_id=actor_user_id)
        if changed:
            _record_change_after_send(db, document_id, tenant_id, actor_user_id)
        db.flush()
    except Exception as exc:
        logger.exception("approval_revocation_failed document_id=%s tenant_id=%s", document_id, tenant_id)
        db.rollback()  # releases the locks the fresh transaction needs
        try:
            with SessionLocal() as fresh:
                invalidate_approvals_for_document(fresh, document_id, tenant_id, actor_user_id=actor_user_id)
                fresh.commit()
        except Exception:  # noqa: BLE001
            logger.exception("approval_may_still_be_usable document_id=%s tenant_id=%s", document_id, tenant_id)
            _mark_unsendable(document_id)
        raise ApprovalRevocationFailed("approval_revocation_failed") from exc


def _mark_unsendable(document_id: UUID) -> None:
    """Change the document data, so the worker no longer finds it matching the approval."""
    try:
        with SessionLocal() as db:
            document = db.get(Document, document_id, with_for_update=True)
            if document:
                document.review_payload = {
                    **(document.review_payload or {}),
                    "revocation_failed": datetime.now(UTC).isoformat(),
                }
                db.commit()
    except Exception:  # noqa: BLE001
        logger.exception("revocation_marker_not_saved document_id=%s", document_id)


def _record_change_after_send(
    db: Session, document_id: UUID, tenant_id: UUID, actor_user_id: UUID | None
) -> None:
    """A bill that was, or may have been, sent is left alone; the later change is recorded."""
    operations = db.scalars(
        select(ErpSyncOperation)
        .join(SupplierInvoice, SupplierInvoice.id == ErpSyncOperation.supplier_invoice_id)
        .where(
            SupplierInvoice.document_id == document_id,
            ErpSyncOperation.tenant_id == tenant_id,
            or_(
                ErpSyncOperation.erp_external_id.is_not(None),
                ErpSyncOperation.status.in_([ErpSyncOperationStatus.SUCCEEDED, ErpSyncOperationStatus.UNCERTAIN]),
            ),
        )
        .execution_options(populate_existing=True)
    )
    for op in operations:
        db.add(
            ApprovalAuditEvent(
                tenant_id=tenant_id,
                approval_id=op.approval_id,
                actor_user_id=actor_user_id,
                action="document_changed_after_send",
                details={"operation_id": str(op.id), "erp_external_id": op.erp_external_id},
            )
        )


def invalidate_approvals_for_document(
    db: Session, document_id: UUID, tenant_id: UUID, *, actor_user_id: UUID | None = None
) -> int:
    inv = db.scalar(
        select(SupplierInvoice).where(
            SupplierInvoice.document_id == document_id,
            SupplierInvoice.tenant_id == tenant_id,
        )
    )
    if not inv:
        return 0
    return invalidate_approvals_for_invoice(db, inv.id, tenant_id, actor_user_id=actor_user_id)
