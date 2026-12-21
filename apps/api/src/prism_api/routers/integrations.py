from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from prism_api.db import get_db
from prism_api.deps import get_current_user, require_roles
from prism_api.models import (
    CatalogSyncRun,
    ErpSyncOperation,
    PurchaseSyncRun,
    User,
    UserRole,
)
from prism_api.services.catalog_sync import run_odoo_catalog_sync
from prism_api.services.odoo_client import OdooClient
from prism_api.services.purchase_sync import run_odoo_purchase_sync
from prism_api.services.erp_sync_authorization import authorize_erp_sync
from prism_api.services.vendor_bill_sync import sync_vendor_bills_from_odoo

router = APIRouter(prefix="/integrations", tags=["integrations"])


@router.get("/status")
def integration_status(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    odoo_ok = False
    odoo_error = None
    try:
        client = OdooClient.from_settings(integration=True)
        client.connect()
        odoo_ok = client.uid is not None
    except Exception as exc:  # noqa: BLE001
        odoo_error = "connection_failed"
        _ = exc
    cat = db.scalar(
        select(CatalogSyncRun)
        .where(CatalogSyncRun.tenant_id == user.tenant_id)
        .order_by(CatalogSyncRun.created_at.desc())
    )
    pur = db.scalar(
        select(PurchaseSyncRun)
        .where(PurchaseSyncRun.tenant_id == user.tenant_id)
        .order_by(PurchaseSyncRun.created_at.desc())
    )
    return {
        "odoo": {"reachable": odoo_ok, "error": odoo_error, "integration_user": True},
        "last_catalog_sync": cat.status.value if cat else None,
        "last_purchase_sync": pur.status.value if pur else None,
    }


@router.post("/sync/catalog")
def sync_catalog(
    user: User = Depends(require_roles(UserRole.ADMIN, UserRole.INTEGRATION)),
    db: Session = Depends(get_db),
) -> dict:
    run = run_odoo_catalog_sync(db, user.tenant_id)
    return {"status": run.status.value, "records_seen": run.records_seen, "records_upserted": run.records_upserted}


@router.post("/sync/purchases")
def sync_purchases(
    user: User = Depends(require_roles(UserRole.ADMIN, UserRole.INTEGRATION)),
    db: Session = Depends(get_db),
) -> dict:
    run = run_odoo_purchase_sync(db, user.tenant_id)
    return {"status": run.status.value, "records_seen": run.records_seen, "records_upserted": run.records_upserted}


@router.post("/sync/vendor-bills")
def sync_vendor_bills(
    user: User = Depends(require_roles(UserRole.ADMIN, UserRole.INTEGRATION)),
    db: Session = Depends(get_db),
) -> dict:
    stats = sync_vendor_bills_from_odoo(db, user.tenant_id)
    db.commit()
    return stats


@router.get("/erp-operations")
def list_erp_operations(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    rows = db.scalars(
        select(ErpSyncOperation)
        .where(ErpSyncOperation.tenant_id == user.tenant_id)
        .order_by(ErpSyncOperation.created_at.desc())
        .limit(100)
    )
    return [
        {
            "id": str(r.id),
            "operation_type": r.operation_type,
            "status": r.status.value,
            "idempotency_key": r.idempotency_key,
            "erp_external_id": r.erp_external_id,
            "attempts": r.attempts,
            "last_error": r.last_error,
            "sync_authorized_at": r.sync_authorized_at.isoformat() if r.sync_authorized_at else None,
            "created_at": r.created_at.isoformat(),
            "finished_at": r.finished_at.isoformat() if r.finished_at else None,
        }
        for r in rows
    ]


@router.post("/erp-operations/{operation_id}/authorize")
def authorize_operation(
    operation_id: UUID,
    user: User = Depends(require_roles(UserRole.ADMIN, UserRole.INTEGRATION)),
    db: Session = Depends(get_db),
) -> dict:
    try:
        op = authorize_erp_sync(
            db,
            tenant_id=user.tenant_id,
            operation_id=operation_id,
            actor_user_id=user.id,
            actor_role=user.role,
        )
        db.commit()
        return {"id": str(op.id), "sync_authorized_at": op.sync_authorized_at.isoformat() if op.sync_authorized_at else None}
    except PermissionError as exc:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post("/erp-operations/{operation_id}/retry")
def retry_operation(
    operation_id: UUID,
    user: User = Depends(require_roles(UserRole.ADMIN, UserRole.INTEGRATION)),
    db: Session = Depends(get_db),
) -> dict:
    op = db.get(ErpSyncOperation, operation_id)
    if not op or op.tenant_id != user.tenant_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="not_found")
    approval = op.approval_id
    from prism_api.models import ReconciliationApproval, ApprovalStatus

    appr = db.get(ReconciliationApproval, approval)
    if not appr or appr.status != ApprovalStatus.APPROVED:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="not_approved")
    if not op.sync_authorized_at:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail="sync_not_authorized")
    try:
        from prism_workers.tasks import enqueue_erp_sync

        enqueue_erp_sync(str(op.id), str(user.tenant_id))
    except Exception:  # noqa: BLE001
        from prism_api.services.erp_vendor_bill import process_sync_operation

        process_sync_operation(db, op.id, user.tenant_id)
        db.commit()
    return {"id": str(op.id), "status": op.status.value, "erp_external_id": op.erp_external_id}