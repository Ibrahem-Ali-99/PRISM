"""Concurrent ERP sync attempts — expect single idempotency row."""

from __future__ import annotations

import json
import sys
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps" / "api" / "src"))

from prism_api.db import SessionLocal  # noqa: E402
from prism_api.models import ErpSyncOperation, ErpSyncOperationStatus  # noqa: E402
from sqlalchemy import func, select  # noqa: E402

OUT = ROOT / "experiments" / "output" / "phase4_concurrency.json"


def _process_once(operation_id: str, tenant_id: str) -> str:
    db = SessionLocal()
    try:
        from prism_api.services.erp_vendor_bill import process_sync_operation

        process_sync_operation(db, uuid.UUID(operation_id), uuid.UUID(tenant_id))
        db.commit()
        return "ok"
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        return repr(exc)
    finally:
        db.close()


def main() -> None:
    db = SessionLocal()
    op = db.scalar(
        select(ErpSyncOperation)
        .where(
            ErpSyncOperation.status == ErpSyncOperationStatus.SUCCEEDED,
            ErpSyncOperation.erp_external_id.is_not(None),
        )
        .order_by(ErpSyncOperation.finished_at.desc())
    )
    if not op:
        payload = {"error": "no_operation_run_phase4_e2e_first"}
        OUT.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        print(json.dumps(payload))
        return
    op_id = str(op.id)
    tenant_id = str(op.tenant_id)
    db.close()
    results = []
    with ThreadPoolExecutor(max_workers=20) as pool:
        futures = [pool.submit(_process_once, op_id, tenant_id) for _ in range(20)]
        for f in as_completed(futures):
            results.append(f.result())
    db = SessionLocal()
    refreshed = db.get(ErpSyncOperation, op.id)
    distinct_bills = db.scalar(
        select(func.count(func.distinct(ErpSyncOperation.erp_external_id))).where(
            ErpSyncOperation.idempotency_key == op.idempotency_key
        )
    )
    payload = {
        "attempts": len(results),
        "successes": sum(1 for r in results if r == "ok"),
        "erp_external_id": refreshed.erp_external_id if refreshed else None,
        "distinct_external_ids_for_key": distinct_bills,
        "results_sample": results[:5],
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(json.dumps(payload, indent=2))


if __name__ == "__main__":
    main()