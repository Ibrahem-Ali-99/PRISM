"""Read-only catalog synchronization from Odoo."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from prism_intelligence.matching.normalize import normalize_identifier, normalize_sku, normalize_text

from prism_api.models import (
    CatalogCustomer,
    CatalogProduct,
    CatalogSupplier,
    CatalogSyncRun,
    CatalogSyncStatus,
    CatalogUnit,
)
from prism_api.services.odoo_client import OdooClient


def _upsert_supplier(db: Session, tenant_id: UUID, row: dict, synced_at: datetime) -> bool:
    ext = row["_ext"]
    existing = db.scalar(
        select(CatalogSupplier).where(
            CatalogSupplier.tenant_id == tenant_id,
            CatalogSupplier.erp_external_id == ext,
        )
    )
    name = row["name"] or "Unnamed supplier"
    if existing:
        existing.name = name
        existing.normalized_name = normalize_text(name)
        existing.erp_freshness_at = synced_at
        existing.is_active = True
        return False
    db.add(
        CatalogSupplier(
            tenant_id=tenant_id,
            name=name,
            normalized_name=normalize_text(name),
            erp_external_id=ext,
            erp_freshness_at=synced_at,
            extra={"supplier_rank": row.get("supplier_rank"), "ref": row.get("ref")},
        )
    )
    return True


def _upsert_customer(db: Session, tenant_id: UUID, row: dict, synced_at: datetime) -> bool:
    ext = row["_ext"]
    existing = db.scalar(
        select(CatalogCustomer).where(
            CatalogCustomer.tenant_id == tenant_id,
            CatalogCustomer.erp_external_id == ext,
        )
    )
    name = row["name"] or "Unnamed customer"
    if existing:
        existing.name = name
        existing.normalized_name = normalize_text(name)
        existing.erp_freshness_at = synced_at
        existing.is_active = True
        return False
    db.add(
        CatalogCustomer(
            tenant_id=tenant_id,
            name=name,
            normalized_name=normalize_text(name),
            erp_external_id=ext,
            erp_freshness_at=synced_at,
            extra={"customer_rank": row.get("customer_rank")},
        )
    )
    return True


def _upsert_product(db: Session, tenant_id: UUID, row: dict, synced_at: datetime) -> bool:
    ext = row["_ext"]
    existing = db.scalar(
        select(CatalogProduct).where(
            CatalogProduct.tenant_id == tenant_id,
            CatalogProduct.erp_external_id == ext,
        )
    )
    sku = row.get("default_code") or None
    name = row.get("name") or sku or "Product"
    payload = dict(
        name=name,
        sku=sku,
        normalized_sku=normalize_sku(sku) if sku else None,
        mpn=row.get("barcode") or None,
        normalized_mpn=normalize_identifier(row.get("barcode")),
        uom_code=(row.get("uom_id") or [None, "EA"])[1] if row.get("uom_id") else "EA",
        specs={"type": row.get("type")},
        erp_freshness_at=synced_at,
        is_active=True,
    )
    if existing:
        for k, v in payload.items():
            setattr(existing, k, v)
        return False
    db.add(CatalogProduct(tenant_id=tenant_id, erp_external_id=ext, **payload))
    return True


def _upsert_unit(db: Session, tenant_id: UUID, row: dict, synced_at: datetime) -> bool:
    ext = row["_ext"]
    code = (row.get("name") or "UNIT")[:40]
    existing = db.scalar(
        select(CatalogUnit).where(CatalogUnit.tenant_id == tenant_id, CatalogUnit.erp_external_id == ext)
    )
    if existing:
        existing.code = code
        existing.name = row.get("name") or code
        existing.last_synced_at = synced_at
        return False
    db.add(
        CatalogUnit(
            tenant_id=tenant_id,
            code=code,
            name=row.get("name") or code,
            erp_external_id=ext,
            last_synced_at=synced_at,
        )
    )
    return True


def run_odoo_catalog_sync(db: Session, tenant_id: UUID) -> CatalogSyncRun:
    run = CatalogSyncRun(tenant_id=tenant_id, source="odoo", status=CatalogSyncStatus.RUNNING)
    db.add(run)
    db.flush()
    synced_at = datetime.now(UTC)
    run.started_at = synced_at
    seen = upserted = 0
    details: dict = {}
    try:
        client = OdooClient.from_settings()
        client.connect()
        for model, domain, fields, handler in [
            (
                "res.partner",
                [["supplier_rank", ">", 0]],
                ["name", "supplier_rank", "ref"],
                _upsert_supplier,
            ),
            (
                "res.partner",
                [["customer_rank", ">", 0]],
                ["name", "customer_rank"],
                _upsert_customer,
            ),
            (
                "product.product",
                [],
                ["name", "default_code", "barcode", "type", "uom_id"],
                _upsert_product,
            ),
            ("uom.uom", [], ["name"], _upsert_unit),
        ]:
            offset = 0
            batch_count = 0
            while True:
                rows = client.search_read(model, domain, fields, limit=200, offset=offset)
                if not rows:
                    break
                for row in rows:
                    row["_ext"] = client.external_id(model, int(row["id"]))
                    seen += 1
                    if handler(db, tenant_id, row, synced_at):
                        upserted += 1
                batch_count += len(rows)
                offset += 200
                if len(rows) < 200:
                    break
            details[model] = batch_count
        run.status = CatalogSyncStatus.SUCCEEDED
        run.records_seen = seen
        run.records_upserted = upserted
        run.details = details
        run.finished_at = datetime.now(UTC)
        db.commit()
        db.refresh(run)
        return run
    except Exception as exc:  # noqa: BLE001
        run.status = CatalogSyncStatus.FAILED
        run.error_message = repr(exc)
        run.records_seen = seen
        run.records_upserted = upserted
        run.finished_at = datetime.now(UTC)
        run.details = details
        db.commit()
        db.refresh(run)
        return run