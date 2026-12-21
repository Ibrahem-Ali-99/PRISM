from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class CatalogSyncRunOut(BaseModel):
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


class SupplierOut(BaseModel):
    id: UUID
    name: str
    normalized_name: str
    erp_external_id: str | None
    erp_freshness_at: datetime | None
    is_active: bool

    model_config = {"from_attributes": True}


class ProductOut(BaseModel):
    id: UUID
    name: str
    sku: str | None
    mpn: str | None
    uom_code: str | None
    specs: dict | None
    erp_external_id: str | None
    erp_freshness_at: datetime | None

    model_config = {"from_attributes": True}


class PaginatedSuppliers(BaseModel):
    items: list[SupplierOut]
    total: int
    page: int
    page_size: int


class PaginatedProducts(BaseModel):
    items: list[ProductOut]
    total: int
    page: int
    page_size: int


class AliasCreate(BaseModel):
    product_id: UUID
    alias_text: str = Field(min_length=2, max_length=500)
    approve: bool = True


class ManualMatchUpdate(BaseModel):
    entity_type: str
    line_index: int | None = None
    supplier_id: UUID | None = None
    product_id: UUID | None = None
    notes: str | None = None