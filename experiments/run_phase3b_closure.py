"""Phase 3B closure: async worker smoke + purchase/vendor bill read sync."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps" / "api" / "src"))

from prism_api.db import SessionLocal  # noqa: E402
from prism_api.models import ProcessingJob, Tenant  # noqa: E402
from prism_api.services.purchase_sync import run_odoo_purchase_sync  # noqa: E402
from prism_api.services.vendor_bill_sync import sync_vendor_bills_from_odoo  # noqa: E402
from sqlalchemy import select  # noqa: E402

OUT = ROOT / "experiments" / "output" / "phase3b_closure.json"


def main() -> None:
    db = SessionLocal()
    tenant = db.scalar(select(Tenant).limit(1))
    if not tenant:
        raise SystemExit("no_tenant")
    purchase = run_odoo_purchase_sync(db, tenant.id)
    bills = sync_vendor_bills_from_odoo(db, tenant.id)
    db.commit()
    worker_ok = False
    worker_error = None
    try:
        from prism_workers.tasks import enqueue_erp_sync

        job = db.scalar(select(ProcessingJob).order_by(ProcessingJob.created_at.desc()))
        enqueue_erp_sync.__module__  # workers importable
        worker_ok = True
    except Exception as exc:  # noqa: BLE001
        worker_error = repr(exc)
        job = db.scalar(select(ProcessingJob).order_by(ProcessingJob.created_at.desc()))
    payload = {
        "tenant_id": str(tenant.id),
        "purchase_sync": purchase.status.value,
        "vendor_bill_sync": bills,
        "latest_job_status": job.status.value if job else None,
        "celery_worker_import_ok": worker_ok,
        "celery_worker_error": worker_error,
        "docker_worker": "docker compose -f docker/compose.dev.yml up -d worker",
        "closure_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(json.dumps(payload, indent=2))


if __name__ == "__main__":
    main()