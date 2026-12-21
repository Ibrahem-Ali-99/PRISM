"""Explicit authorization gate before outbound ERP synchronization."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.orm import Session

from prism_api.models import ErpSyncOperation, ErpSyncOperationStatus, UserRole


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
    op = db.get(ErpSyncOperation, operation_id)
    if not op or op.tenant_id != tenant_id:
        raise ValueError("operation_not_found")
    if op.status == ErpSyncOperationStatus.SUCCEEDED:
        return op
    op.sync_authorized_at = datetime.now(UTC)
    op.sync_authorized_by_user_id = actor_user_id
    return op