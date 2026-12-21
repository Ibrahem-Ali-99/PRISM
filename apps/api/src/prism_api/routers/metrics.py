from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from prism_api.db import get_db
from prism_api.deps import require_roles
from prism_api.models import (
    AuditEvent,
    Document,
    DocumentIngestionEvent,
    DocumentStatus,
    JobStatus,
    ProcessingJob,
    User,
    UserRole,
)
from prism_api.schemas import OverviewMetrics

router = APIRouter(prefix="/metrics", tags=["metrics"])


@router.get("/overview", response_model=OverviewMetrics)
def overview_metrics(
    user: User = Depends(require_roles(UserRole.ADMIN, UserRole.REVIEWER)),
    db: Session = Depends(get_db),
) -> OverviewMetrics:
    tid = user.tenant_id
    docs = db.execute(
        select(Document.status, func.count())
        .where(Document.tenant_id == tid)
        .group_by(Document.status)
    ).all()
    counts = {status.value: count for status, count in docs}
    jobs = db.execute(
        select(ProcessingJob.status, func.count())
        .where(ProcessingJob.tenant_id == tid)
        .group_by(ProcessingJob.status)
    ).all()
    job_counts = {status.value: count for status, count in jobs}
    since = datetime.now(UTC) - timedelta(hours=24)
    audit_24h = db.scalar(
        select(func.count())
        .select_from(AuditEvent)
        .where(AuditEvent.tenant_id == tid, AuditEvent.created_at >= since)
    )
    canonical_total = db.scalar(
        select(func.count())
        .select_from(Document)
        .where(Document.tenant_id == tid, Document.status != DocumentStatus.DUPLICATE)
    )
    duplicate_ingestions = db.scalar(
        select(func.count())
        .select_from(DocumentIngestionEvent)
        .where(DocumentIngestionEvent.tenant_id == tid)
    )
    return OverviewMetrics(
        documents_total=canonical_total or 0,
        documents_ready=counts.get(DocumentStatus.READY.value, 0),
        documents_processing=counts.get(DocumentStatus.PROCESSING.value, 0)
        + counts.get(DocumentStatus.QUEUED.value, 0),
        documents_failed=counts.get(DocumentStatus.FAILED.value, 0),
        documents_duplicate=duplicate_ingestions or 0,
        jobs_pending=job_counts.get(JobStatus.PENDING.value, 0),
        jobs_running=job_counts.get(JobStatus.RUNNING.value, 0),
        audit_events_24h=audit_24h or 0,
    )