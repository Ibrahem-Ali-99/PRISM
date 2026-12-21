"""Phase 4B failure injection + concurrency on last successful fresh integration op."""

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
from prism_api.services.odoo_client import OdooClient  # noqa: E402
from sqlalchemy import func, select  # noqa: E402

OUT = ROOT / "experiments" / "output" / "phase4b_recovery.json"


def _sync_once(operation_id: str, tenant_id: str) -> str:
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
        OUT.write_text(json.dumps({"error": "no_succeeded_operation"}), encoding="utf-8")
        print('{"error":"run_phase4b_fresh_integration_first"}')
        return
    op_id, tenant_id = str(op.id), str(op.tenant_id)
    ext_before = op.erp_external_id
    db.close()

    client = OdooClient.from_settings()
    client.connect()
    draft_count_before = client.execute_kw(
        "account.move", "search_count", [[["move_type", "=", "in_invoice"], ["state", "=", "draft"]]], allow_write=False
    )

    results = []
    with ThreadPoolExecutor(max_workers=20) as pool:
        futures = [pool.submit(_sync_once, op_id, tenant_id) for _ in range(20)]
        for f in as_completed(futures):
            results.append(f.result())

    db = SessionLocal()
    refreshed = db.get(ErpSyncOperation, uuid.UUID(op_id))
    distinct = db.scalar(
        select(func.count(func.distinct(ErpSyncOperation.erp_external_id))).where(
            ErpSyncOperation.idempotency_key == refreshed.idempotency_key
        )
    )
    draft_count_after = client.execute_kw(
        "account.move", "search_count", [[["move_type", "=", "in_invoice"], ["state", "=", "draft"]]], allow_write=False
    )

    # Simulated interrupted worker: mark processing then recover
    sim = db.get(ErpSyncOperation, uuid.UUID(op_id))
    sim.status = ErpSyncOperationStatus.PROCESSING
    db.commit()
    recover = _sync_once(op_id, tenant_id)
    db.refresh(sim)

    post_attempt = db.scalar(
        select(func.count())
        .select_from(ErpSyncOperation)
        .where(ErpSyncOperation.idempotency_key == refreshed.idempotency_key)
    )
    db.close()

    try:
        client = OdooClient.from_settings(integration=True)
        client.connect()
        client.execute_kw("account.move", "action_post", [[1]], {}, allow_write=True)
        forbidden_post = "unexpected_ok"
    except PermissionError:
        forbidden_post = "blocked"
    except Exception as exc:  # noqa: BLE001
        forbidden_post = repr(exc)

    payload = {
        "concurrent_attempts": len(results),
        "concurrent_ok": sum(1 for r in results if r == "ok"),
        "erp_external_id": refreshed.erp_external_id,
        "unchanged_external_id": refreshed.erp_external_id == ext_before,
        "distinct_external_ids_for_key": distinct,
        "odoo_draft_count_delta": draft_count_after - draft_count_before,
        "interrupted_worker_recover": recover,
        "outbox_rows_for_key": post_attempt,
        "integration_action_post": forbidden_post,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(json.dumps(payload, indent=2))


if __name__ == "__main__":
    main()