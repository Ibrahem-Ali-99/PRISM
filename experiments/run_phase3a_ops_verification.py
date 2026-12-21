"""Operational verification: DB, Odoo sync, duplicate safety."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps" / "api" / "src"))

from sqlalchemy import func, select

from prism_api.db import SessionLocal
from prism_api.models import CatalogProduct, CatalogSupplier, CatalogSyncRun, CatalogSyncStatus, Tenant, User, UserRole
from prism_api.security import hash_password
from prism_api.services.catalog_sync import run_odoo_catalog_sync

OUT = Path(__file__).resolve().parent / "output" / "phase3a_ops_verification.json"


def _ensure_tenant(db) -> Tenant:
    tenant = db.scalar(select(Tenant).limit(1))
    if tenant:
        return tenant
    tenant = Tenant(name="OpsVerify")
    db.add(tenant)
    db.flush()
    db.add(
        User(
            tenant_id=tenant.id,
            email="ops@prism.local",
            full_name="Ops",
            role=UserRole.ADMIN,
            password_hash=hash_password("OpsVerify123!"),
        )
    )
    db.commit()
    return tenant


def main() -> None:
    report: dict = {"steps": []}
    try:
        db = SessionLocal()
        db.execute(select(func.now()))
        report["steps"].append({"db": "ok"})
    except Exception as exc:  # noqa: BLE001
        report["steps"].append({"db": "failed", "error": repr(exc)})
        OUT.write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(json.dumps(report, indent=2))
        return

    db = SessionLocal()
    tenant = _ensure_tenant(db)
    r1 = run_odoo_catalog_sync(db, tenant.id)
    time.sleep(1)
    r2 = run_odoo_catalog_sync(db, tenant.id)
    sup_count = db.scalar(select(func.count()).select_from(CatalogSupplier).where(CatalogSupplier.tenant_id == tenant.id))
    prod_count = db.scalar(select(func.count()).select_from(CatalogProduct).where(CatalogProduct.tenant_id == tenant.id))
    report["odoo_sync"] = {
        "run1_status": r1.status.value,
        "run2_status": r2.status.value,
        "run1_seen": r1.records_seen,
        "run2_seen": r2.records_seen,
        "run1_upserted": r1.records_upserted,
        "run2_upserted": r2.records_upserted,
        "suppliers_after": sup_count,
        "products_after": prod_count,
        "duplicate_safe": r2.records_upserted == 0 or r2.records_upserted < r1.records_upserted,
    }
    report["steps"].append({"odoo_sync": r1.status.value})
    db.close()
    OUT.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()