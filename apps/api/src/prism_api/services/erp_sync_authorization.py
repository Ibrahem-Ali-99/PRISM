"""Explicit authorization gate before outbound ERP synchronization."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.orm import Session

from prism_api.models import ApprovalAuditEvent, ErpSyncOperation, ErpSyncOperationStatus, UserRole


def lock_operation(db: Session, operation_id: UUID) -> ErpSyncOperation | None:
    """Lock the operation row until commit and read its committed state."""
    return db.get(ErpSyncOperation, operation_id, with_for_update=True, populate_existing=True)


def clear_sync_authorization(db: Session, op: ErpSyncOperation, *, actor_user_id: UUID | None = None) -> None:
    """Drop an unused authorization, keeping who gave it in the approval's audit trail."""
    if not op.sync_authorized_at:
        return
    db.add(
        ApprovalAuditEvent(
            tenant_id=op.tenant_id,
            approval_id=op.approval_id,
            actor_user_id=actor_user_id,
            action="sync_authorization_invalidated",
            details={
                "operation_id": str(op.id),
                "authorized_at": op.sync_authorized_at.isoformat(),
                "authorized_by_user_id": str(op.sync_authorized_by_user_id),
            },
        )
    )
    op.sync_authorized_at = None
    op.sync_authorized_by_user_id = None


def authorize_erp_sync(
    db: Session,
    *,
    tenant_id: UUID,
    operation_id: UUID,
    actor_user_id: UUID,
    actor_role: UserRole,
) -> ErpSyncOperation:
    if actor_role not in {UserRole.ADMIN, UserRole.INTEGRATION}:
        raise PermissionError("sync_authorizer_role_required")
    op = lock_operation(db, operation_id)
    if not op or op.tenant_id != tenant_id:
        raise ValueError("operation_not_found")
    if op.status == ErpSyncOperationStatus.SUCCEEDED:
        return op
    op.sync_authorized_at = datetime.now(UTC)
    op.sync_authorized_by_user_id = actor_user_id
    return op