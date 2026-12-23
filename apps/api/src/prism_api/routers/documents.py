from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import delete, func, or_, select
from sqlalchemy.orm import Session

from prism_api.db import get_db
from prism_api.deps import get_current_user, require_roles
from prism_api.models import (
    Document,
    DocumentExtraction,
    DocumentStatus,
    JobStatus,
    ProcessingJob,
    User,
    UserRole,
)
from prism_api.schemas import DocumentListResponse, DocumentOut, ExtractionVersionOut, ReviewUpdate
from prism_api.services.audit import record_audit
from prism_api.services.documents import UploadResult, absolute_document_path, save_upload
from prism_api.schemas_catalog import ManualMatchUpdate
from prism_api.services.approval import document_data
from prism_api.services.approval_invalidation import revoke_for_document_change
from prism_api.services.entity_resolution import resolve_document_entities
from prism_api.services.extraction import next_extraction_version
from prism_api.models import CatalogProduct, CatalogSupplier, DocumentEntityMatch, MatchResolutionStatus

router = APIRouter(prefix="/documents", tags=["documents"])


@router.get("", response_model=DocumentListResponse)
def list_documents(
    q: str | None = None,
    status_filter: str | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DocumentListResponse:
    stmt = select(Document).where(Document.tenant_id == user.tenant_id)
    if q:
        like = f"%{q}%"
        stmt = stmt.where(or_(Document.filename.ilike(like), Document.content_sha256.ilike(like)))
    if status_filter:
        stmt = stmt.where(Document.status == status_filter)
    count_stmt = select(func.count()).select_from(Document).where(Document.tenant_id == user.tenant_id)
    if q:
        like = f"%{q}%"
        count_stmt = count_stmt.where(
            or_(Document.filename.ilike(like), Document.content_sha256.ilike(like))
        )
    if status_filter:
        count_stmt = count_stmt.where(Document.status == status_filter)
    total = db.scalar(count_stmt) or 0
    items = db.scalars(
        stmt.order_by(Document.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return DocumentListResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/{document_id}", response_model=DocumentOut)
def get_document(
    document_id: UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Document:
    doc = db.get(Document, document_id)
    if not doc or doc.tenant_id != user.tenant_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    return doc


@router.get("/{document_id}/preview")
def preview_document(
    document_id: UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileResponse:
    doc = db.get(Document, document_id)
    if not doc or doc.tenant_id != user.tenant_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    path = absolute_document_path(doc)
    if not path.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File missing on disk")
    return FileResponse(path, media_type=doc.content_type, filename=doc.filename)


def _document_out(result: UploadResult) -> DocumentOut:
    doc = result.document
    base = DocumentOut.model_validate(doc)
    return base.model_copy(
        update={
            "duplicate_ingestion": result.duplicate_ingestion,
            "ingestion_event_id": result.ingestion_event_id,
        }
    )


@router.post("/upload", response_model=DocumentOut)
async def upload_document(
    file: UploadFile = File(...),
    user: User = Depends(require_roles(UserRole.ADMIN, UserRole.REVIEWER, UserRole.INTEGRATION)),
    db: Session = Depends(get_db),
) -> DocumentOut:
    result = await save_upload(db, tenant_id=user.tenant_id, user_id=user.id, upload=file)
    if result.job is not None:
        from prism_workers.tasks import enqueue_document_job  # noqa: WPS433 — runtime import

        task_id = enqueue_document_job(str(result.job.id))
        result.job.celery_task_id = task_id
    db.commit()
    db.refresh(result.document)
    return _document_out(result)


@router.patch("/{document_id}/review", response_model=DocumentOut)
def update_review(
    document_id: UUID,
    body: ReviewUpdate,
    user: User = Depends(require_roles(UserRole.ADMIN, UserRole.REVIEWER)),
    db: Session = Depends(get_db),
) -> Document:
    doc = db.get(Document, document_id)
    if not doc or doc.tenant_id != user.tenant_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    prior = doc.review_payload or {}
    version = int(prior.get("extraction_version") or next_extraction_version(db, doc.id))
    history = list(prior.get("history") or [])
    history.append(
        {
            "kind": "reviewer_correction",
            "version": version,
            "notes": body.notes,
        }
    )
    before = document_data(prior)
    doc.review_payload = {
        **prior,
        "corrected": True,
        "fields": body.fields,
        "line_items": body.line_items,
        "notes": body.notes,
        "review_version": version,
        "history": history,
    }
    if document_data(doc.review_payload) != before:
        revoke_for_document_change(db, doc.id, user.tenant_id, actor_user_id=user.id)
    record_audit(
        db,
        tenant_id=user.tenant_id,
        actor_user_id=user.id,
        action="document.review_updated",
        resource_type="document",
        resource_id=str(doc.id),
        details={"field_keys": list(body.fields.keys())},
    )
    db.commit()
    db.refresh(doc)
    return doc


@router.post("/{document_id}/entity-matching/run")
def run_entity_matching(
    document_id: UUID,
    user: User = Depends(require_roles(UserRole.ADMIN, UserRole.REVIEWER)),
    db: Session = Depends(get_db),
) -> dict:
    doc = db.get(Document, document_id)
    if not doc or doc.tenant_id != user.tenant_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    block = resolve_document_entities(db, doc)
    record_audit(
        db,
        tenant_id=user.tenant_id,
        actor_user_id=user.id,
        action="document.entity_matching_run",
        resource_type="document",
        resource_id=str(doc.id),
    )
    return block


@router.patch("/{document_id}/entity-matching/manual")
def manual_entity_match(
    document_id: UUID,
    body: ManualMatchUpdate,
    user: User = Depends(require_roles(UserRole.ADMIN, UserRole.REVIEWER)),
    db: Session = Depends(get_db),
) -> dict:
    doc = db.get(Document, document_id)
    if not doc or doc.tenant_id != user.tenant_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    before = document_data(doc.review_payload)
    payload = dict(doc.review_payload or {})
    block = dict(payload.get("entity_matching") or {})
    if body.entity_type == "supplier" and body.supplier_id:
        sup = db.get(CatalogSupplier, body.supplier_id)
        if not sup or sup.tenant_id != user.tenant_id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Supplier not found")
        block["supplier"] = {
            "status": "manual",
            "selected_id": str(sup.id),
            "selected_display": sup.name,
            "confidence": 1.0,
            "auto_matched": False,
            "explanation": body.notes or "Manual supplier selection",
            "candidates": [],
        }
    elif body.entity_type == "product" and body.product_id is not None and body.line_index is not None:
        prod = db.get(CatalogProduct, body.product_id)
        if not prod or prod.tenant_id != user.tenant_id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")
        lines = list(block.get("line_items") or [])
        while len(lines) <= body.line_index:
            lines.append({})
        lines[body.line_index] = {
            "line_index": body.line_index,
            "status": "manual",
            "selected_id": str(prod.id),
            "selected_display": prod.name,
            "confidence": 1.0,
            "auto_matched": False,
            "explanation": body.notes or "Manual product selection",
            "candidates": [],
        }
        block["line_items"] = lines
    else:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid manual match payload")
    payload["entity_matching"] = block
    doc.review_payload = payload
    if document_data(payload) != before:
        revoke_for_document_change(db, doc.id, user.tenant_id, actor_user_id=user.id)
    # One match per entity: reconciliation must not pick up the one this replaces.
    db.execute(
        delete(DocumentEntityMatch).where(
            DocumentEntityMatch.document_id == doc.id,
            DocumentEntityMatch.entity_type == body.entity_type,
            DocumentEntityMatch.line_index == (body.line_index if body.entity_type == "product" else None),
        )
    )
    db.add(
        DocumentEntityMatch(
            tenant_id=user.tenant_id,
            document_id=doc.id,
            entity_type=body.entity_type,
            line_index=body.line_index,
            status=MatchResolutionStatus.MANUAL,
            selected_supplier_id=body.supplier_id,
            selected_product_id=body.product_id,
            confidence=1.0,
            auto_matched=False,
            payload=block,
        )
    )
    record_audit(
        db,
        tenant_id=user.tenant_id,
        actor_user_id=user.id,
        action="document.entity_matching_manual",
        resource_type="document",
        resource_id=str(doc.id),
        details={"entity_type": body.entity_type, "line_index": body.line_index},
    )
    db.commit()
    return block


@router.get("/{document_id}/extractions", response_model=list[ExtractionVersionOut])
def list_extractions(
    document_id: UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[DocumentExtraction]:
    doc = db.get(Document, document_id)
    if not doc or doc.tenant_id != user.tenant_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    return list(
        db.scalars(
            select(DocumentExtraction)
            .where(
                DocumentExtraction.document_id == document_id,
                DocumentExtraction.tenant_id == user.tenant_id,
            )
            .order_by(DocumentExtraction.version)
        )
    )


@router.post("/{document_id}/reprocess", response_model=DocumentOut)
def reprocess_document(
    document_id: UUID,
    user: User = Depends(require_roles(UserRole.ADMIN, UserRole.REVIEWER)),
    db: Session = Depends(get_db),
) -> Document:
    doc = db.get(Document, document_id)
    if not doc or doc.tenant_id != user.tenant_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    if doc.is_sample:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Sample fixtures are not reprocessed")
    job = ProcessingJob(
        tenant_id=user.tenant_id,
        document_id=doc.id,
        status=JobStatus.PENDING,
    )
    db.add(job)
    doc.status = DocumentStatus.QUEUED
    db.flush()
    from prism_workers.tasks import enqueue_document_job  # noqa: WPS433

    job.celery_task_id = enqueue_document_job(str(job.id))
    record_audit(
        db,
        tenant_id=user.tenant_id,
        actor_user_id=user.id,
        action="document.reprocess_requested",
        resource_type="document",
        resource_id=str(doc.id),
        details={"job_id": str(job.id)},
    )
    db.commit()
    db.refresh(doc)
    return doc