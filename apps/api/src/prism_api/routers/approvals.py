from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from prism_api.db import get_db
from prism_api.deps import require_roles
from prism_api.models import ApprovalStatus, ReconciliationApproval, User, UserRole
from prism_api.services.approval import approve_reconciliation, reject_reconciliation, submit_for_approval
from prism_api.services.audit import record_audit

router = APIRouter(prefix="/approvals", tags=["approvals"])


@router.get("")
def list_approvals(
    user: User = Depends(require_roles(UserRole.ADMIN, UserRole.REVIEWER)),
    db: Session = Depends(get_db),
    status_filter: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, le=200),
) -> dict:
    stmt = (
        select(ReconciliationApproval)
        .where(ReconciliationApproval.tenant_id == user.tenant_id)
        .order_by(ReconciliationApproval.submitted_at.desc())
        .limit(limit)
    )
    if status_filter:
        try:
            stmt = stmt.where(ReconciliationApproval.status == ApprovalStatus(status_filter))
        except ValueError as exc:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="invalid_status") from exc
    rows = db.scalars(stmt).all()
    return {
        "items": [
            {
                "id": str(r.id),
                "status": r.status.value,
                "supplier_invoice_id": str(r.supplier_invoice_id),
                "reconciliation_run_id": str(r.reconciliation_run_id),
                "reviewer_user_id": str(r.reviewer_user_id),
                "approver_user_id": str(r.approver_user_id) if r.approver_user_id else None,
                "submitted_at": r.submitted_at.isoformat(),
                "decided_at": r.decided_at.isoformat() if r.decided_at else None,
            }
            for r in rows
        ],
        "total": len(rows),
    }


@router.post("/reconciliation-runs/{run_id}/submit")
def submit(
    run_id: UUID,
    user: User = Depends(require_roles(UserRole.REVIEWER, UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> dict:
    try:
        row = submit_for_approval(
            db,
            tenant_id=user.tenant_id,
            reconciliation_run_id=run_id,
            reviewer_user_id=user.id,
            reviewer_role=user.role,
        )
        db.commit()
        record_audit(
            db,
            tenant_id=user.tenant_id,
            actor_user_id=user.id,
            action="approval_submitted",
            resource_type="reconciliation_approval",
            resource_id=str(row.id),
        )
        db.commit()
        return {"id": str(row.id), "status": row.status.value}
    except PermissionError as exc:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post("/{approval_id}/approve")
def approve(
    approval_id: UUID,
    user: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> dict:
    try:
        row, op = approve_reconciliation(
            db,
            tenant_id=user.tenant_id,
            approval_id=approval_id,
            approver_user_id=user.id,
            approver_role=user.role,
        )
        db.commit()
        return {
            "approval_id": str(row.id),
            "status": row.status.value,
            "erp_operation_id": str(op.id),
            "erp_operation_status": op.status.value,
        }
    except PermissionError as exc:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post("/{approval_id}/reject")
def reject(
    approval_id: UUID,
    user: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> dict:
    try:
        row = reject_reconciliation(
            db,
            tenant_id=user.tenant_id,
            approval_id=approval_id,
            approver_user_id=user.id,
            approver_role=user.role,
        )
        db.commit()
        return {"id": str(row.id), "status": row.status.value}
    except PermissionError as exc:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get("/{approval_id}")
def get_approval(
    approval_id: UUID,
    user: User = Depends(require_roles(UserRole.ADMIN, UserRole.REVIEWER)),
    db: Session = Depends(get_db),
) -> dict:
    row = db.get(ReconciliationApproval, approval_id)
    if not row or row.tenant_id != user.tenant_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="not_found")
    return {
        "id": str(row.id),
        "status": row.status.value,
        "reviewer_user_id": str(row.reviewer_user_id),
        "approver_user_id": str(row.approver_user_id) if row.approver_user_id else None,
        "payload_hash": row.transaction_payload_hash,
        "submitted_at": row.submitted_at.isoformat(),
        "decided_at": row.decided_at.isoformat() if row.decided_at else None,
    }