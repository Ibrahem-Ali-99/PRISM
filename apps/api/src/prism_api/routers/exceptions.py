from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from prism_api.db import get_db
from prism_api.deps import get_current_user, require_roles
from prism_api.models import (
    ExceptionResolutionEvent,
    ExceptionWorkflowStatus,
    ReconciliationExceptionRecord,
    User,
    UserRole,
)
from prism_api.schemas_reconciliation import ExceptionAssignBody, ExceptionOut, ExceptionResolveBody

router = APIRouter(prefix="/exceptions", tags=["exceptions"])


@router.get("", response_model=list[ExceptionOut])
def list_exceptions(
    severity: str | None = Query(None),
    status_filter: str | None = Query(None, alias="status"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ReconciliationExceptionRecord]:
    q = select(ReconciliationExceptionRecord).where(ReconciliationExceptionRecord.tenant_id == user.tenant_id)
    if severity:
        q = q.where(ReconciliationExceptionRecord.severity == severity)
    if status_filter:
        q = q.where(ReconciliationExceptionRecord.workflow_status == status_filter)
    return list(db.scalars(q.order_by(ReconciliationExceptionRecord.created_at.desc()).limit(200)))


@router.patch("/{exception_id}/assign", response_model=ExceptionOut)
def assign_exception(
    exception_id: UUID,
    body: ExceptionAssignBody,
    user: User = Depends(require_roles(UserRole.ADMIN, UserRole.REVIEWER)),
    db: Session = Depends(get_db),
) -> ReconciliationExceptionRecord:
    row = db.get(ReconciliationExceptionRecord, exception_id)
    if not row or row.tenant_id != user.tenant_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="not_found")
    row.assigned_to = body.assigned_to
    row.workflow_status = ExceptionWorkflowStatus.ASSIGNED
    db.add(
        ExceptionResolutionEvent(
            tenant_id=user.tenant_id,
            exception_id=row.id,
            actor_user_id=user.id,
            action="assigned",
            details={"assigned_to": str(body.assigned_to)},
        )
    )
    db.commit()
    db.refresh(row)
    return row


@router.post("/{exception_id}/resolve", response_model=ExceptionOut)
def resolve_exception(
    exception_id: UUID,
    body: ExceptionResolveBody,
    user: User = Depends(require_roles(UserRole.ADMIN, UserRole.REVIEWER)),
    db: Session = Depends(get_db),
) -> ReconciliationExceptionRecord:
    row = db.get(ReconciliationExceptionRecord, exception_id)
    if not row or row.tenant_id != user.tenant_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="not_found")
    row.workflow_status = ExceptionWorkflowStatus.RESOLVED
    db.add(
        ExceptionResolutionEvent(
            tenant_id=user.tenant_id,
            exception_id=row.id,
            actor_user_id=user.id,
            action=body.action,
            note=body.note,
        )
    )
    db.commit()
    db.refresh(row)
    return row