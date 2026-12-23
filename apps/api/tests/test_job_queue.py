"""A queued document is visible to the worker, processed once, and never left waiting silently."""

from __future__ import annotations

import io
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from prism_api.db import SessionLocal
from prism_api.main import app
from prism_api.models import (
    Document,
    DocumentStatus,
    JobStatus,
    ProcessingJob,
    Tenant,
    User,
    UserRole,
)
from prism_api.security import hash_password
from prism_workers import tasks

client = TestClient(app)


@pytest.fixture
def user():
    with SessionLocal() as db:
        tenant = Tenant(name=f"Q-{uuid.uuid4().hex[:8]}")
        db.add(tenant)
        db.flush()
        row = User(tenant_id=tenant.id, email=f"q-{uuid.uuid4().hex}@example.com", full_name="Q",
                   role=UserRole.ADMIN, password_hash=hash_password("x-password"))
        db.add(row)
        db.commit()
        email, tenant_id = row.email, tenant.id
    token = client.post("/api/v1/auth/login", json={"email": email, "password": "x-password"}).json()["access_token"]
    return {"tenant_id": tenant_id, "headers": {"Authorization": f"Bearer {token}"}}


@pytest.fixture
def queued(monkeypatch):
    """Job ids handed to the queue, with what another connection could see at that moment."""
    sent: list[tuple[str, bool]] = []

    def enqueue(job_id: str) -> str:
        with SessionLocal() as db:
            sent.append((job_id, db.get(ProcessingJob, uuid.UUID(job_id)) is not None))
        return f"task-{len(sent)}"

    monkeypatch.setattr(tasks, "enqueue_document_job", enqueue)
    return sent


def upload(user, content: bytes | None = None) -> dict:
    content = content or uuid.uuid4().bytes
    response = client.post("/api/v1/documents/upload", headers=user["headers"],
                           files={"file": ("a.txt", io.BytesIO(content), "text/plain")})
    assert response.status_code == 200, response.text
    return response.json()


def job_of(document_id: str) -> ProcessingJob:
    with SessionLocal() as db:
        return db.query(ProcessingJob).filter_by(document_id=uuid.UUID(document_id)).one()


def status_of(document_id: str) -> DocumentStatus:
    with SessionLocal() as db:
        return db.get(Document, uuid.UUID(document_id)).status


def test_the_job_is_committed_before_it_is_queued(user, queued):
    body = upload(user)
    assert [visible for _, visible in queued] == [True]
    assert job_of(body["id"]).celery_task_id == "task-1"


def test_reprocess_commits_the_job_before_queueing_it(user, queued):
    document_id = upload(user)["id"]
    response = client.post(f"/api/v1/documents/{document_id}/reprocess", headers=user["headers"])
    assert response.status_code == 200, response.text
    assert [visible for _, visible in queued] == [True, True]


def test_an_upload_survives_a_queue_that_is_down(user, monkeypatch):
    def unavailable(_job_id):
        raise ConnectionError("broker down")

    monkeypatch.setattr(tasks, "enqueue_document_job", unavailable)
    body = upload(user)
    assert body["status"] == "queued"
    assert job_of(body["id"]).status == JobStatus.PENDING  # recovery will queue it


def test_a_job_delivered_twice_is_processed_once(user, queued, monkeypatch):
    document_id = upload(user)["id"]
    calls = []

    def extract(path):
        calls.append(path)
        raise ValueError("unreadable")

    monkeypatch.setattr(tasks, "run_hybrid_extraction", extract)
    job_id = str(job_of(document_id).id)
    with pytest.raises(ValueError, match="unreadable"):
        tasks.process_document(job_id)
    assert tasks.process_document(job_id) == "not_pending"
    assert len(calls) == 1


# --- recovery ---


def recover(monkeypatch, *, queue_empty: bool = True, after: int = 0) -> None:
    from prism_api.services import job_queue

    monkeypatch.setattr(job_queue, "queue_is_empty", lambda: queue_empty)
    with SessionLocal() as db:
        job_queue.recover_document_jobs(db, now=datetime.now(UTC) + timedelta(seconds=after))


def sent_again(queued, document_id: str) -> int:
    return [job_id for job_id, _ in queued].count(str(job_of(document_id).id)) - 1


@pytest.mark.parametrize(("after", "queue_empty", "again"), [(5, True, 0), (60, True, 1), (60, False, 0)])
def test_only_a_job_the_queue_no_longer_holds_is_queued_again(user, queued, monkeypatch, after, queue_empty, again):
    document_id = upload(user)["id"]
    recover(monkeypatch, queue_empty=queue_empty, after=after)
    assert sent_again(queued, document_id) == again
    assert status_of(document_id) == DocumentStatus.QUEUED


@pytest.mark.parametrize("queue_empty", [True, False])
def test_a_job_waiting_too_long_is_shown_as_failed_and_not_run_later(user, queued, monkeypatch, queue_empty):
    document_id = upload(user)["id"]
    recover(monkeypatch, queue_empty=queue_empty, after=3600)
    job = job_of(document_id)
    assert (job.status, status_of(document_id)) == (JobStatus.FAILED, DocumentStatus.FAILED)
    assert "not processed" in job.error_message
    assert tasks.process_document(str(job.id)) == "not_pending"  # a late delivery does nothing
    assert status_of(document_id) == DocumentStatus.FAILED


def test_a_job_whose_worker_stopped_is_shown_as_failed(user, queued, monkeypatch):
    document_id = upload(user)["id"]
    with SessionLocal() as db:
        job = db.get(ProcessingJob, job_of(document_id).id)
        job.status, job.started_at = JobStatus.RUNNING, datetime.now(UTC)
        db.get(Document, uuid.UUID(document_id)).status = DocumentStatus.PROCESSING
        db.commit()
    recover(monkeypatch, after=60)
    assert status_of(document_id) == DocumentStatus.PROCESSING
    recover(monkeypatch, after=3600)
    assert (job_of(document_id).status, status_of(document_id)) == (JobStatus.FAILED, DocumentStatus.FAILED)


def test_an_older_job_is_not_run_beside_a_newer_one(user, queued, monkeypatch):
    document_id = upload(user)["id"]
    first = job_of(document_id).id
    client.post(f"/api/v1/documents/{document_id}/reprocess", headers=user["headers"])
    recover(monkeypatch, after=60)
    assert [job_id for job_id, _ in queued].count(str(first)) == 1
    with SessionLocal() as db:
        assert db.get(ProcessingJob, first).status == JobStatus.FAILED
    assert status_of(document_id) == DocumentStatus.QUEUED
