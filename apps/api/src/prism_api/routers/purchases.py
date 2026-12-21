from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from prism_api.db import get_db
from prism_api.deps import require_roles
from prism_api.models import PurchaseSyncRun, User, UserRole
from prism_api.schemas_reconciliation import PurchaseSyncRunOut
from prism_api.services.audit import record_audit
from prism_api.services.purchase_sync import run_odoo_purchase_sync

router = APIRouter(prefix="/purchases", tags=["purchases"])


@router.post("/sync/odoo", response_model=PurchaseSyncRunOut)
def trigger_purchase_sync(
    user: User = Depends(require_roles(UserRole.ADMIN, UserRole.INTEGRATION)),
    db: Session = Depends(get_db),
) -> PurchaseSyncRun:
    run = run_odoo_purchase_sync(db, user.tenant_id)
    record_audit(
        db,
        tenant_id=user.tenant_id,
        actor_user_id=user.id,
        action="purchase_sync_odoo",
        resource_type="purchase_sync_run",
        resource_id=str(run.id),
        details={"status": run.status.value, "records_seen": run.records_seen},
    )
    return run