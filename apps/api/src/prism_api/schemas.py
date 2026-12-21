from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field

from prism_api.models import DocumentStatus, JobStatus, UserRole


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserOut(BaseModel):
    id: UUID
    email: EmailStr
    full_name: str
    role: UserRole
    tenant_id: UUID

    model_config = {"from_attributes": True}


class DocumentOut(BaseModel):
    id: UUID
    filename: str
    content_type: str
    content_sha256: str
    byte_size: int
    status: DocumentStatus
    is_sample: bool
    review_payload: dict | None
    created_at: datetime
    updated_at: datetime
    duplicate_ingestion: bool = False
    ingestion_event_id: UUID | None = None

    model_config = {"from_attributes": True}


class ExtractionVersionOut(BaseModel):
    id: UUID
    version: int
    extraction_method: str
    created_at: datetime

    model_config = {"from_attributes": True}


class DocumentListResponse(BaseModel):
    items: list[DocumentOut]
    total: int
    page: int
    page_size: int


class JobOut(BaseModel):
    id: UUID
    document_id: UUID
    status: JobStatus
    celery_task_id: str | None
    error_message: str | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None

    model_config = {"from_attributes": True}


class OverviewMetrics(BaseModel):
    documents_total: int
    documents_ready: int
    documents_processing: int
    documents_failed: int
    documents_duplicate: int
    jobs_pending: int
    jobs_running: int
    audit_events_24h: int


class AuditEventOut(BaseModel):
    id: UUID
    action: str
    resource_type: str
    resource_id: str
    details: dict | None
    created_at: datetime

    model_config = {"from_attributes": True}


class ReviewUpdate(BaseModel):
    fields: dict = Field(default_factory=dict)
    line_items: list[dict] = Field(default_factory=list)
    notes: str | None = None