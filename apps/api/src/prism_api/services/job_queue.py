"""Hand committed processing jobs to the worker, and recover the ones it never ran."""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

import redis
from prism_api.config import settings
from prism_api.models import Document, DocumentStatus, JobStatus, ProcessingJob
from sqlalchemy import select, update
from sqlalchemy.orm import Session

log = logging.getLogger(__name__)


def dispatch_document_job(db: Session, job: ProcessingJob) -> None:
    """Queue a job that is already committed, so the worker can always find it.

    A queue that cannot be reached leaves the job pending for `recover_document_jobs`.
    """
    from prism_workers.tasks import enqueue_document_job

    try:
        job.celery_task_id = enqueue_document_job(str(job.id))
        db.commit()
    except Exception:
        db.rollback()
        log.warning("document job %s was not queued; recovery will retry", job.id, exc_info=True)


def queue_is_empty() -> bool:
    """True only when the broker answers and holds no waiting message."""
    try:
        client = redis.Redis.from_url(settings.redis_url, socket_timeout=5)
        return client.llen("default") == 0
    except redis.RedisError:
        return False


def _fail(db: Session, job: ProcessingJob, was: JobStatus, reason: str, now: datetime) -> bool:
    """Fail the job unless it moved on since it was read."""
    changed = db.execute(
        update(ProcessingJob)
        .where(ProcessingJob.id == job.id, ProcessingJob.status == was)
        .values(status=JobStatus.FAILED, error_message=reason, finished_at=now)
        .returning(ProcessingJob.id)
    ).first()
    return changed is not None


def _show_failed(db: Session, document_id, reason: str) -> None:
    document = db.get(Document, document_id)
    if document and document.status in {DocumentStatus.QUEUED, DocumentStatus.PROCESSING}:
        document.status = DocumentStatus.FAILED
        document.review_payload = document.review_payload or {
            "source": "job_recovery", "processing_error": reason, "needs_review": True,
        }


def recover_document_jobs(db: Session, *, now: datetime | None = None) -> None:
    """Requeue lost jobs and show the ones that cannot finish as failed.

    A job is queued again only when the queue holds no message at all. A second delivery is
    harmless: the worker claims a pending job once.
    """
    now = now or datetime.now(UTC)
    requeue_before = now - timedelta(seconds=settings.job_requeue_after_seconds)
    fail_before = now - timedelta(seconds=settings.job_fail_after_seconds)
    jobs = db.scalars(
        select(ProcessingJob)
        .where(ProcessingJob.status.in_([JobStatus.PENDING, JobStatus.RUNNING]))
        .order_by(ProcessingJob.created_at)
    ).all()
    lost = []
    for job in jobs:
        if job.status == JobStatus.RUNNING:
            if job.started_at and job.started_at < fail_before:
                reason = "the worker stopped while processing; reprocess the document"
                if _fail(db, job, JobStatus.RUNNING, reason, now):
                    _show_failed(db, job.document_id, reason)
            continue
        if job.created_at > requeue_before:
            continue
        newer = db.scalar(
            select(ProcessingJob.id)
            .where(ProcessingJob.document_id == job.document_id, ProcessingJob.created_at > job.created_at)
            .limit(1)
        )
        if newer:
            _fail(db, job, JobStatus.PENDING, "replaced by a newer job", now)
        elif job.created_at < fail_before:
            reason = "not processed in time; check the worker and reprocess the document"
            if _fail(db, job, JobStatus.PENDING, reason, now):
                _show_failed(db, job.document_id, reason)
        else:
            lost.append(job)
    db.commit()
    if lost and queue_is_empty():
        for job in lost:
            dispatch_document_job(db, job)
