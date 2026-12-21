"""Read-only Odoo purchase sync probe."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from uuid import UUID

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps" / "api" / "src"))

from prism_api.db import SessionLocal  # noqa: E402
from prism_api.models import PurchaseOrder, GoodsReceipt, PurchaseOrderLine  # noqa: E402
from prism_api.services.purchase_sync import run_odoo_purchase_sync  # noqa: E402
from sqlalchemy import func, select  # noqa: E402

OUT = ROOT / "experiments" / "output" / "phase3b_purchase_sync.json"


def main() -> None:
    from prism_api.models import Tenant

    db = SessionLocal()
    tenant = db.scalar(select(Tenant).limit(1))
    if not tenant:
        OUT.write_text(json.dumps({"error": "no_tenant"}), encoding="utf-8")
        return
    run1 = run_odoo_purchase_sync(db, tenant.id)
    run2 = run_odoo_purchase_sync(db, tenant.id)
    payload = {
        "tenant_id": str(tenant.id),
        "run1": {
            "status": run1.status.value,
            "seen": run1.records_seen,
            "upserted": run1.records_upserted,
        },
        "run2": {
            "status": run2.status.value,
            "seen": run2.records_seen,
            "upserted": run2.records_upserted,
        },
        "duplicate_safe": run2.records_upserted == 0 or run1.records_upserted >= run2.records_upserted,
        "purchase_orders": db.scalar(select(func.count()).select_from(PurchaseOrder).where(PurchaseOrder.tenant_id == tenant.id)),
        "po_lines": db.scalar(select(func.count()).select_from(PurchaseOrderLine).where(PurchaseOrderLine.tenant_id == tenant.id)),
        "goods_receipts": db.scalar(select(func.count()).select_from(GoodsReceipt).where(GoodsReceipt.tenant_id == tenant.id)),
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(json.dumps(payload, indent=2))


if __name__ == "__main__":
    main()