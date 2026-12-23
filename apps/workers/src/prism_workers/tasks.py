"""Document processing jobs with Phase 2A hybrid extraction."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from prism_api.db import SessionLocal
from prism_api.models import Document, DocumentStatus, JobStatus, ProcessingJob
from prism_api.services.approval_invalidation import (
    ApprovalRevocationFailed,
    revoke_for_document_change,
)
from prism_api.services.documents import absolute_document_path
from prism_api.services.extraction import persist_extraction
from prism_intelligence.pipeline import run_hybrid_extraction
from sqlalchemy import update

from prism_workers.celery_app import celery_app


@celery_app.task(name="prism.process_document")
def process_document(job_id: str) -> str:
    db = SessionLocal()
    try:
        job = db.get(ProcessingJob, UUID(job_id))
        if not job:
            return "missing_job"
        document = db.get(Document, job.document_id)
        if not document:
            job.status = JobStatus.FAILED
            job.error_message = "document_missing"
            job.finished_at = datetime.now(UTC)
            db.commit()
            return "document_missing"
        if document.tenant_id != job.tenant_id:
            job.status = JobStatus.FAILED
            job.error_message = "tenant_mismatch"
            job.finished_at = datetime.now(UTC)
            db.commit()
            return "tenant_mismatch"

        claimed = db.execute(
            update(ProcessingJob)
            .where(ProcessingJob.id == job.id, ProcessingJob.status == JobStatus.PENDING)
            .values(status=JobStatus.RUNNING, started_at=datetime.now(UTC))
            .returning(ProcessingJob.id)
        ).first()
        if not claimed:  # delivered twice, or recovery already gave up on it
            db.rollback()
            return "not_pending"
        document.status = DocumentStatus.PROCESSING
        db.commit()

        try:
            representation = run_hybrid_extraction(absolute_document_path(document))
            persist_extraction(
                db,
                document=document,
                payload=representation.to_review_payload(extraction_version=0),
                extraction_method=representation.processing.primary_method,
            )
            try:
                from prism_api.services.entity_resolution import resolve_document_entities

                resolve_document_entities(db, document)
            except ApprovalRevocationFailed:
                raise
            except Exception:  # noqa: BLE001
                pass
            document.status = DocumentStatus.READY
            job.status = JobStatus.SUCCEEDED
            job.finished_at = datetime.now(UTC)
            db.commit()
            return "succeeded"
        except Exception as exc:  # noqa: BLE001
            try:  # the error replaces the document's data, so an earlier approval no longer holds
                revoke_for_document_change(db, document.id, document.tenant_id)
            except ApprovalRevocationFailed:
                pass  # logged; the sync worker refuses a document that no longer matches
            document.status = DocumentStatus.FAILED
            document.review_payload = {
                "source": "extraction_pipeline",
                "processing_error": repr(exc),
                "needs_review": True,
            }
            job.status = JobStatus.FAILED
            job.error_message = repr(exc)
            job.finished_at = datetime.now(UTC)
            db.commit()
            raise
    finally:
        db.close()


def enqueue_document_job(job_id: str) -> str:
    async_result = process_document.delay(job_id)
    return async_result.id


@celery_app.task(name="prism.process_erp_sync")
def process_erp_sync(operation_id: str, tenant_id: str) -> str:
    db = SessionLocal()
    try:
        from prism_api.services.erp_vendor_bill import process_sync_operation

        operation = process_sync_operation(db, UUID(operation_id), UUID(tenant_id))
        db.commit()
        return operation.status.value
    except Exception as exc:  # noqa: BLE001
        db.commit()
        return f"failed:{exc!r}"
    finally:
        db.close()


def enqueue_erp_sync(operation_id: str, tenant_id: str) -> str:
    return process_erp_sync.delay(operation_id, tenant_id).id