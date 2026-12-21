import hashlib
import shutil
from pathlib import Path
from uuid import UUID, uuid4

from fastapi import UploadFile
from prism_api.config import settings
from prism_api.models import (
    Document,
    DocumentFingerprint,
    DocumentIngestionEvent,
    DocumentStatus,
    JobStatus,
    ProcessingJob,
)
from prism_api.services.audit import record_audit
from sqlalchemy import select, text
from sqlalchemy.orm import Session


def _safe_upload_basename(filename: str | None) -> str:
    raw = (filename or "upload.bin").strip()
    if not raw or "/" in raw or "\\" in raw or ".." in raw:
        raise ValueError("invalid_filename")
    base = Path(raw).name
    if not base or base in {".", ".."}:
        raise ValueError("invalid_filename")
    return base


def tenant_storage_dir(tenant_id: UUID) -> Path:
    path = settings.storage_root / str(tenant_id)
    path.mkdir(parents=True, exist_ok=True)
    return path


def _advisory_lock(db: Session, tenant_id: UUID, digest: str) -> None:
    material = f"{tenant_id}:{digest}".encode()
    key = int.from_bytes(hashlib.sha256(material).digest()[:8], "big") % (2**63 - 1)
    db.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": key})


class UploadResult:
    def __init__(
        self,
        document: Document,
        job: ProcessingJob | None,
        *,
        duplicate_ingestion: bool = False,
        ingestion_event_id: UUID | None = None,
    ) -> None:
        self.document = document
        self.job = job
        self.duplicate_ingestion = duplicate_ingestion
        self.ingestion_event_id = ingestion_event_id


async def save_upload(
    db: Session,
    *,
    tenant_id: UUID,
    user_id: UUID,
    upload: UploadFile,
) -> UploadResult:
    raw = await upload.read()
    if len(raw) > settings.max_upload_bytes:
        raise ValueError("upload_too_large")
    digest = hashlib.sha256(raw).hexdigest()
    filename = _safe_upload_basename(upload.filename)
    content_type = upload.content_type or "application/octet-stream"

    _advisory_lock(db, tenant_id, digest)
    fingerprint = db.scalar(
        select(DocumentFingerprint).where(
            DocumentFingerprint.tenant_id == tenant_id,
            DocumentFingerprint.content_sha256 == digest,
        )
    )
    if fingerprint:
        canonical = db.get(Document, fingerprint.document_id)
        if not canonical:
            raise RuntimeError("fingerprint_orphan")
        event = DocumentIngestionEvent(
            tenant_id=tenant_id,
            canonical_document_id=canonical.id,
            uploaded_by=user_id,
            filename=filename,
            content_sha256=digest,
            byte_size=len(raw),
            content_type=content_type,
        )
        db.add(event)
        db.flush()
        record_audit(
            db,
            tenant_id=tenant_id,
            actor_user_id=user_id,
            action="document.duplicate_ingestion",
            resource_type="document",
            resource_id=str(canonical.id),
            details={
                "ingestion_event_id": str(event.id),
                "sha256": digest,
                "filename": filename,
            },
        )
        return UploadResult(
            canonical,
            None,
            duplicate_ingestion=True,
            ingestion_event_id=event.id,
        )

    doc_id = uuid4()
    storage_dir = tenant_storage_dir(tenant_id)
    rel_path = storage_dir / f"{doc_id}_{filename}"
    rel_path.write_bytes(raw)

    document = Document(
        id=doc_id,
        tenant_id=tenant_id,
        uploaded_by=user_id,
        filename=filename,
        content_type=content_type,
        content_sha256=digest,
        byte_size=len(raw),
        storage_path=str(rel_path.relative_to(settings.storage_root)).replace("\\", "/"),
        status=DocumentStatus.QUEUED,
    )
    db.add(document)
    db.flush()

    fp = DocumentFingerprint(
        tenant_id=tenant_id,
        content_sha256=digest,
        document_id=document.id,
    )
    db.add(fp)
    db.flush()

    job = ProcessingJob(
        tenant_id=tenant_id,
        document_id=document.id,
        status=JobStatus.PENDING,
    )
    db.add(job)
    db.flush()

    record_audit(
        db,
        tenant_id=tenant_id,
        actor_user_id=user_id,
        action="document.uploaded",
        resource_type="document",
        resource_id=str(document.id),
        details={"filename": document.filename, "sha256": digest, "bytes": document.byte_size},
    )
    return UploadResult(document, job)


def absolute_document_path(document: Document) -> Path:
    root = settings.storage_root.resolve()
    relative = Path(str(document.storage_path).replace("\\", "/"))
    path = (root / relative).resolve()
    try:
        path.relative_to(root)
    except ValueError as exc:
        raise ValueError("invalid_storage_path") from exc
    return path


def delete_document_files(document: Document) -> None:
    path = absolute_document_path(document)
    if path.exists():
        path.unlink()
    parent = path.parent
    if parent.exists() and not any(parent.iterdir()):
        shutil.rmtree(parent, ignore_errors=True)