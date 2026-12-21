"""Phase 5 security regression — path traversal and approval gating."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

import pytest

from prism_api.config import settings
from prism_api.services.documents import _safe_upload_basename, absolute_document_path


def test_absolute_document_path_rejects_traversal(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "storage_root", tmp_path)
    doc = MagicMock()
    doc.storage_path = "../outside.pdf"
    with pytest.raises(ValueError, match="invalid_storage_path"):
        absolute_document_path(doc)


def test_safe_upload_basename_rejects_traversal():
    with pytest.raises(ValueError, match="invalid_filename"):
        _safe_upload_basename("../../etc/passwd")
    assert _safe_upload_basename("invoice.pdf") == "invoice.pdf"


def test_absolute_document_path_allows_tenant_relative(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "storage_root", tmp_path)
    inner = tmp_path / "tenant-a" / "file.pdf"
    inner.parent.mkdir(parents=True)
    inner.write_bytes(b"%PDF")
    doc = MagicMock()
    doc.storage_path = Path("tenant-a/file.pdf")
    assert absolute_document_path(doc) == inner.resolve()