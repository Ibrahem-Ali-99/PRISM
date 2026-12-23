"""Sending a bill writes no contact records, Odoo calls time out, and revocation failures are not hidden."""
# ruff: noqa: F811 — pytest fixtures are imported and then named as arguments

from __future__ import annotations

import logging
import socket
import threading
import uuid
from types import SimpleNamespace

import pytest
from prism_api.models import (
    ApprovalStatus,
    Document,
    ErpSyncOperationStatus,
    JobStatus,
    ProcessingJob,
    ReconciliationApproval,
    SupplierInvoice,
)
from prism_api.services import approval_invalidation, entity_resolution, odoo_client
from prism_api.services.extraction import persist_extraction
from prism_api.services.odoo_client import OdooClient
from prism_workers import tasks
from test_erp_sync_reauthorization import ctx, odoo  # noqa: F401 — shared fixtures


def test_sending_a_bill_changes_no_company_partner_or_user_record(ctx, odoo):
    ctx.approve()
    ctx.authorize()
    assert ctx.sync().status == ErpSyncOperationStatus.SUCCEEDED
    assert [c for c in odoo.writes if c.startswith("res.")] == []
    assert odoo.logins == {"integration"}


def test_sender_without_email_fails_before_any_bill(ctx, odoo):
    odoo.user_email = False
    ctx.approve()
    ctx.authorize()
    with pytest.raises(RuntimeError, match="odoo_integration_user_has_no_email"):
        ctx.sync()
    assert odoo.bills == {}
    assert odoo.writes == []
    assert ctx.op.status == ErpSyncOperationStatus.PENDING  # safe to retry once the email is set
    assert "set an email" in ctx.op.last_error


@pytest.mark.parametrize("call", ["purchase.order.action_create_invoice", "account.move.write"])
def test_timeout_during_a_write_is_uncertain_and_never_resent(ctx, odoo, call):
    ctx.approve()
    ctx.authorize()
    odoo.lost_replies[call] = TimeoutError("timed out")
    with pytest.raises(TimeoutError):
        ctx.sync()
    assert ctx.op.status == ErpSyncOperationStatus.UNCERTAIN
    sent = list(odoo.writes)
    try:
        ctx.sync()
    except RuntimeError as exc:
        assert "uncertain_outcome" in str(exc)
    assert odoo.writes == sent


class SilentServer:
    """Accepts requests and never answers, or hangs up without answering."""

    def __init__(self, *, hang_up: bool) -> None:
        self.hang_up = hang_up
        self.requests = 0
        self.held: list[socket.socket] = []
        self.sock = socket.create_server(("127.0.0.1", 0))
        self.url = f"http://127.0.0.1:{self.sock.getsockname()[1]}"
        threading.Thread(target=self._serve, daemon=True).start()

    def _serve(self) -> None:
        while True:
            try:
                conn, _ = self.sock.accept()
            except OSError:
                return
            conn.recv(65536)
            self.requests += 1
            if self.hang_up:
                conn.close()
            else:
                self.held.append(conn)

    def close(self) -> None:
        for conn in self.held:
            conn.close()
        self.sock.close()


def _connect_in_thread(url: str) -> list[BaseException]:
    errors: list[BaseException] = []

    def run() -> None:
        try:
            OdooClient(url, "db", "user", "password").connect()
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    thread.join(timeout=10)
    assert not thread.is_alive(), "the Odoo call did not time out"
    return errors


def test_a_silent_odoo_times_out(monkeypatch):
    monkeypatch.setattr(odoo_client, "ODOO_TIMEOUT_SECONDS", 0.5, raising=False)
    server = SilentServer(hang_up=False)
    try:
        assert isinstance(_connect_in_thread(server.url)[0], TimeoutError)
    finally:
        server.close()


def test_a_dropped_connection_is_not_resent():
    server = SilentServer(hang_up=True)
    try:
        assert _connect_in_thread(server.url)
    finally:
        server.close()
    assert server.requests == 1


def _attach_document(ctx) -> Document:
    document = Document(
        tenant_id=ctx.tenant_id,
        uploaded_by=ctx.admin_id,
        filename="invoice.pdf",
        content_type="application/pdf",
        content_sha256=uuid.uuid4().hex,
        byte_size=1,
        storage_path="x",
        review_payload={},
    )
    ctx.db.add(document)
    ctx.db.flush()
    ctx.db.get(SupplierInvoice, ctx.invoice_id).document_id = document.id
    ctx.db.commit()
    return document


@pytest.fixture
def failing_revocation(monkeypatch):
    """Make the first revocation attempts fail; `failures` says how many."""
    state = SimpleNamespace(failures=1)
    real = approval_invalidation.invalidate_approvals_for_invoice

    def revoke(*args):
        if state.failures:
            state.failures -= 1
            raise RuntimeError("revocation_boom")
        return real(*args)

    monkeypatch.setattr(approval_invalidation, "invalidate_approvals_for_invoice", revoke)
    return state


def _extract(db, document):
    persist_extraction(db, document=document, payload={}, extraction_method="test")


def _match(db, document):
    entity_resolution.resolve_document_entities(db, document)


@pytest.mark.parametrize("change", [_extract, _match])
def test_failed_revocation_is_raised_logged_and_blocks_sync(ctx, odoo, failing_revocation, caplog, change):
    document = _attach_document(ctx)
    approval_id = ctx.approve().id
    ctx.authorize()
    with caplog.at_level(logging.ERROR), pytest.raises(approval_invalidation.ApprovalRevocationFailed):
        change(ctx.db, document)
    assert "approval_revocation_failed" in caplog.text
    assert ctx.db.get(ReconciliationApproval, approval_id, populate_existing=True).status == ApprovalStatus.REVOKED
    with pytest.raises(PermissionError):
        ctx.sync()
    assert odoo.bills == {}


def test_revocation_that_keeps_failing_is_logged_as_still_usable(ctx, failing_revocation, caplog):
    failing_revocation.failures = 2
    document = _attach_document(ctx)
    ctx.approve()
    with caplog.at_level(logging.ERROR), pytest.raises(approval_invalidation.ApprovalRevocationFailed):
        _extract(ctx.db, document)
    assert "approval_may_still_be_usable" in caplog.text


def test_worker_does_not_hide_a_failed_revocation(ctx, failing_revocation, monkeypatch):
    document = _attach_document(ctx)
    ctx.approve()
    job = ProcessingJob(tenant_id=ctx.tenant_id, document_id=document.id)
    ctx.db.add(job)
    ctx.db.commit()
    extracted = SimpleNamespace(
        to_review_payload=lambda **_: {}, processing=SimpleNamespace(primary_method="test")
    )
    monkeypatch.setattr(tasks, "run_hybrid_extraction", lambda _path: extracted)
    monkeypatch.setattr(tasks, "persist_extraction", lambda db, **_: None)  # fail in matching only
    with pytest.raises(approval_invalidation.ApprovalRevocationFailed):
        tasks.process_document(str(job.id))
    assert ctx.db.get(ProcessingJob, job.id, populate_existing=True).status == JobStatus.FAILED
