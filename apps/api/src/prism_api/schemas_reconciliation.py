from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel


class PurchaseSyncRunOut(BaseModel):
    id: UUID
    source: str
    status: str
    started_at: datetime | None
    finished_at: datetime | None
    records_seen: int
    records_upserted: int
    error_message: str | None
    details: dict | None

    model_config = {"from_attributes": True}


class ReconciliationRunOut(BaseModel):
    id: UUID
    supplier_invoice_id: UUID
    status: str
    outcome: str | None
    duration_ms: int | None
    result_payload: dict | None
    started_at: datetime | None
    finished_at: datetime | None
    created_at: datetime

    model_config = {"from_attributes": True}


class ExceptionOut(BaseModel):
    id: UUID
    reconciliation_run_id: UUID
    supplier_invoice_id: UUID
    reason_code: str
    severity: str
    workflow_status: str
    line_index: int | None
    message: str
    expected_values: dict | None
    observed_values: dict | None
    assigned_to: UUID | None
    created_at: datetime

    model_config = {"from_attributes": True}


class ExceptionAssignBody(BaseModel):
    assigned_to: UUID


class ExceptionResolveBody(BaseModel):
    note: str
    action: str = "resolved"


class ReconciliationWorkspaceOut(BaseModel):
    invoice: dict
    purchase_order: dict | None
    goods_receipts: list[dict]
    latest_run: ReconciliationRunOut | None
    tolerance_policy: dict