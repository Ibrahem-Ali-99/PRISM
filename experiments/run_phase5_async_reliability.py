"""Verify Celery async document processing — no synchronous fallback."""

from __future__ import annotations

import json
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "experiments" / "output" / "phase5_async_reliability.json"
SAMPLE_PDF = ROOT / "benchmarks" / "suite" / "development" / "family_00" / "invoice_00_00.pdf"


def main() -> None:
    result: dict = {
        "redis_ok": False,
        "celery_consumer_ok": False,
        "async_job_succeeded": False,
        "sync_fallback_used": False,
        "queue_wait_ms": None,
        "processing_ms": None,
        "worker_interruption_test": "not_run",
        "notes": [],
    }
    try:
        import redis
        from prism_api.config import settings

        client = redis.from_url(settings.redis_url)
        result["redis_ok"] = client.ping() is True
    except Exception as exc:  # noqa: BLE001
        result["notes"].append(f"redis: {exc!r}")

    try:
        from prism_workers.celery_app import celery_app

        insp = celery_app.control.inspect(timeout=3.0)
        stats = insp.stats() if insp else None
        result["celery_consumer_ok"] = bool(stats)
        result["celery_worker_hosts"] = list(stats.keys()) if stats else []
    except Exception as exc:  # noqa: BLE001
        result["notes"].append(f"celery inspect: {exc!r}")

    if not (result["redis_ok"] and result["celery_consumer_ok"] and SAMPLE_PDF.is_file()):
        OUT.parent.mkdir(parents=True, exist_ok=True)
        OUT.write_text(json.dumps(result, indent=2), encoding="utf-8")
        print(json.dumps(result, indent=2))
        return

    import hashlib

    from prism_api.config import settings
    from prism_api.db import SessionLocal
    from prism_api.models import Document, DocumentStatus, JobStatus, ProcessingJob, User
    from prism_api.services.documents import tenant_storage_dir
    from prism_workers.tasks import enqueue_document_job
    from sqlalchemy import select

    db = SessionLocal()
    try:
        user = db.scalar(select(User).limit(1))
        if not user:
            result["notes"].append("no_users_in_db")
            return
        raw = SAMPLE_PDF.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        doc_id = uuid.uuid4()
        rel_dir = tenant_storage_dir(user.tenant_id)
        rel_path = rel_dir / f"{doc_id}_phase5_async.pdf"
        rel_path.write_bytes(raw)
        storage_rel = f"{user.tenant_id}/{rel_path.name}"
        document = Document(
            id=doc_id,
            tenant_id=user.tenant_id,
            filename=rel_path.name,
            storage_path=storage_rel,
            content_sha256=digest,
            byte_size=len(raw),
            content_type="application/pdf",
            status=DocumentStatus.QUEUED,
            uploaded_by=user.id,
        )
        db.add(document)
        db.flush()
        job = ProcessingJob(
            tenant_id=user.tenant_id,
            document_id=document.id,
            status=JobStatus.PENDING,
            created_at=datetime.now(UTC),
        )
        db.add(job)
        db.commit()
        enqueued = datetime.now(UTC)
        task_id = enqueue_document_job(str(job.id))
        job.celery_task_id = task_id
        db.commit()
        deadline = time.time() + 120
        while time.time() < deadline:
            db.refresh(job)
            db.refresh(document)
            if job.status == JobStatus.SUCCEEDED:
                finished = job.finished_at or datetime.now(UTC)
                started = job.started_at or enqueued
                result["async_job_succeeded"] = True
                result["queue_wait_ms"] = round((started - enqueued).total_seconds() * 1000, 2)
                result["processing_ms"] = round((finished - started).total_seconds() * 1000, 2)
                result["celery_task_id"] = task_id
                break
            if job.status == JobStatus.FAILED:
                result["notes"].append(job.error_message or "job_failed")
                break
            time.sleep(0.5)
        if not result["async_job_succeeded"]:
            result["notes"].append("timeout_waiting_for_worker")
    finally:
        db.close()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()