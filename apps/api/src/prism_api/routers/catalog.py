from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from prism_intelligence.matching.normalize import normalize_text

from prism_api.db import get_db
from prism_api.deps import get_current_user, require_roles
from prism_api.models import (
    CatalogProduct,
    CatalogProductAlias,
    CatalogSupplier,
    CatalogSyncRun,
    User,
    UserRole,
)
from prism_api.schemas_catalog import (
    AliasCreate,
    PaginatedProducts,
    PaginatedSuppliers,
    CatalogSyncRunOut,
    ProductOut,
    SupplierOut,
)
from prism_api.services.audit import record_audit
from prism_api.services.catalog_sync import run_odoo_catalog_sync

router = APIRouter(prefix="/catalog", tags=["catalog"])


@router.post("/sync/odoo", response_model=CatalogSyncRunOut)
def trigger_odoo_sync(
    user: User = Depends(require_roles(UserRole.ADMIN, UserRole.INTEGRATION)),
    db: Session = Depends(get_db),
) -> CatalogSyncRun:
    run = run_odoo_catalog_sync(db, user.tenant_id)
    record_audit(
        db,
        tenant_id=user.tenant_id,
        actor_user_id=user.id,
        action="catalog_sync_odoo",
        resource_type="catalog_sync_run",
        resource_id=str(run.id),
        details={"status": run.status.value, "records_seen": run.records_seen},
    )
    return run


@router.get("/sync/runs", response_model=list[CatalogSyncRunOut])
def list_sync_runs(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    limit: int = Query(default=20, ge=1, le=100),
) -> list[CatalogSyncRun]:
    return list(
        db.scalars(
            select(CatalogSyncRun)
            .where(CatalogSyncRun.tenant_id == user.tenant_id)
            .order_by(CatalogSyncRun.created_at.desc())
            .limit(limit)
        ).all()
    )


@router.get("/suppliers", response_model=PaginatedSuppliers)
def list_suppliers(
    q: str | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedSuppliers:
    stmt = select(CatalogSupplier).where(CatalogSupplier.tenant_id == user.tenant_id)
    if q:
        like = f"%{q.lower()}%"
        stmt = stmt.where(
            or_(CatalogSupplier.normalized_name.ilike(like), CatalogSupplier.name.ilike(f"%{q}%"))
        )
    count_stmt = select(func.count()).select_from(CatalogSupplier).where(CatalogSupplier.tenant_id == user.tenant_id)
    if q:
        like = f"%{q.lower()}%"
        count_stmt = count_stmt.where(
            or_(CatalogSupplier.normalized_name.ilike(like), CatalogSupplier.name.ilike(f"%{q}%"))
        )
    total = db.scalar(count_stmt) or 0
    items = db.scalars(
        stmt.order_by(CatalogSupplier.name).offset((page - 1) * page_size).limit(page_size)
    ).all()
    return PaginatedSuppliers(
        items=[SupplierOut.model_validate(i) for i in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/suppliers/{supplier_id}", response_model=SupplierOut)
def get_supplier(
    supplier_id: UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CatalogSupplier:
    row = db.get(CatalogSupplier, supplier_id)
    if not row or row.tenant_id != user.tenant_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Supplier not found")
    return row


@router.get("/products", response_model=PaginatedProducts)
def list_products(
    q: str | None = None,
    supplier_id: UUID | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedProducts:
    stmt = select(CatalogProduct).where(CatalogProduct.tenant_id == user.tenant_id)
    if q:
        like = f"%{q}%"
        stmt = stmt.where(
            or_(
                CatalogProduct.name.ilike(like),
                CatalogProduct.sku.ilike(like),
                CatalogProduct.mpn.ilike(like),
            )
        )
    count_stmt = select(func.count()).select_from(CatalogProduct).where(CatalogProduct.tenant_id == user.tenant_id)
    if q:
        like = f"%{q}%"
        count_stmt = count_stmt.where(
            or_(CatalogProduct.name.ilike(like), CatalogProduct.sku.ilike(like), CatalogProduct.mpn.ilike(like))
        )
    total = db.scalar(count_stmt) or 0
    items = db.scalars(
        stmt.order_by(CatalogProduct.name).offset((page - 1) * page_size).limit(page_size)
    ).all()
    return PaginatedProducts(
        items=[ProductOut.model_validate(i) for i in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/products/{product_id}", response_model=ProductOut)
def get_product(
    product_id: UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CatalogProduct:
    row = db.get(CatalogProduct, product_id)
    if not row or row.tenant_id != user.tenant_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")
    return row


@router.post("/aliases", status_code=status.HTTP_201_CREATED)
def create_product_alias(
    body: AliasCreate,
    user: User = Depends(require_roles(UserRole.ADMIN, UserRole.REVIEWER)),
    db: Session = Depends(get_db),
) -> dict:
    product = db.get(CatalogProduct, body.product_id)
    if not product or product.tenant_id != user.tenant_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")
    row = CatalogProductAlias(
        tenant_id=user.tenant_id,
        product_id=product.id,
        alias_text=body.alias_text.strip(),
        normalized_alias=normalize_text(body.alias_text),
        approved=body.approve,
        approved_by=user.id if body.approve else None,
    )
    db.add(row)
    db.commit()
    record_audit(
        db,
        tenant_id=user.tenant_id,
        actor_user_id=user.id,
        action="catalog_alias_created",
        resource_type="catalog_product_alias",
        resource_id=str(row.id),
        details={"product_id": str(product.id), "alias": body.alias_text},
    )
    return {"id": str(row.id), "approved": row.approved}