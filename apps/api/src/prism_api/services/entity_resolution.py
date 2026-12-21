"""Document entity resolution against tenant catalog."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from prism_intelligence.matching import HybridMatcher
from prism_intelligence.matching.types import CatalogProduct, CatalogSupplier, EntityQuery, MatchResult

from prism_api.config import settings
from prism_api.models import (
    CatalogProductAlias,
    CatalogSupplierProductIdentifier,
    CatalogProduct as DbProduct,
    CatalogSupplier as DbSupplier,
    CatalogSupplierProductIdentifier as DbSpi,
    Document,
    DocumentEntityMatch,
    MatchResolutionStatus,
)


def _load_matcher(db: Session, tenant_id: UUID) -> HybridMatcher:
    suppliers_db = db.scalars(select(DbSupplier).where(DbSupplier.tenant_id == tenant_id, DbSupplier.is_active)).all()
    products_db = db.scalars(select(DbProduct).where(DbProduct.tenant_id == tenant_id, DbProduct.is_active)).all()
    aliases = db.scalars(select(CatalogProductAlias).where(CatalogProductAlias.tenant_id == tenant_id)).all()
    alias_map: dict[str, list[str]] = {}
    for al in aliases:
        alias_map.setdefault(str(al.product_id), []).append(al.alias_text)
    spi_rows = db.scalars(select(DbSpi).where(DbSpi.tenant_id == tenant_id)).all()
    supplier_skus: dict[str, dict[str, str]] = {}
    for spi in spi_rows:
        supplier_skus.setdefault(str(spi.product_id), {})[str(spi.supplier_id)] = spi.supplier_sku

    suppliers = [
        CatalogSupplier(
            id=str(s.id),
            tenant_id=str(s.tenant_id),
            name=s.name,
            normalized_name=s.normalized_name,
            erp_external_id=s.erp_external_id,
            aliases=(s.extra or {}).get("aliases", []),
        )
        for s in suppliers_db
    ]
    products = [
        CatalogProduct(
            id=str(p.id),
            tenant_id=str(p.tenant_id),
            name=p.name,
            sku=p.sku,
            normalized_sku=p.normalized_sku,
            mpn=p.mpn,
            normalized_mpn=p.normalized_mpn,
            uom=p.uom_code,
            specs=p.specs or {},
            supplier_ids=list(supplier_skus.get(str(p.id), {}).keys()),
            supplier_skus=supplier_skus.get(str(p.id), {}),
            aliases=alias_map.get(str(p.id), []),
            embedding=p.embedding,
        )
        for p in products_db
    ]
    return HybridMatcher(suppliers, products, enable_semantic=settings.enable_semantic_matching)


def _result_payload(result: MatchResult) -> dict:
    return result.model_dump(mode="json")


def _persist_match(
    db: Session,
    *,
    tenant_id: UUID,
    document_id: UUID,
    entity_type: str,
    line_index: int | None,
    result: MatchResult,
    supplier_id: UUID | None = None,
    product_id: UUID | None = None,
) -> DocumentEntityMatch:
    status = MatchResolutionStatus(result.status.value)
    row = DocumentEntityMatch(
        tenant_id=tenant_id,
        document_id=document_id,
        entity_type=entity_type,
        line_index=line_index,
        status=status,
        selected_supplier_id=supplier_id,
        selected_product_id=product_id,
        confidence=result.confidence,
        auto_matched=result.auto_matched,
        payload=_result_payload(result),
    )
    db.add(row)
    return row


def resolve_document_entities(db: Session, document: Document) -> dict:
    payload = document.review_payload or {}
    fields = payload.get("fields") or {}
    line_items = payload.get("line_items") or []
    matcher = _load_matcher(db, document.tenant_id)

    db.execute(
        delete(DocumentEntityMatch).where(
            DocumentEntityMatch.document_id == document.id,
            DocumentEntityMatch.tenant_id == document.tenant_id,
        )
    )

    vendor_fv = fields.get("vendor") or {}
    vendor_text = vendor_fv.get("normalized") or vendor_fv.get("value") or vendor_fv.get("raw") or ""
    supplier_result = matcher.match_supplier(
        EntityQuery(tenant_id=str(document.tenant_id), raw_text=vendor_text)
    )
    supplier_uuid = UUID(supplier_result.selected_id) if supplier_result.selected_id else None
    _persist_match(
        db,
        tenant_id=document.tenant_id,
        document_id=document.id,
        entity_type="supplier",
        line_index=None,
        result=supplier_result,
        supplier_id=supplier_uuid,
    )

    line_matches: list[dict] = []
    for idx, line in enumerate(line_items):
        sku = line.get("sku") or ""
        desc = line.get("description") or ""
        raw = sku or desc
        product_result = matcher.match_product(
            EntityQuery(
                tenant_id=str(document.tenant_id),
                raw_text=raw,
                sku=sku,
                supplier_id=supplier_result.selected_id,
                supplier_name=vendor_text,
            )
        )
        product_uuid = UUID(product_result.selected_id) if product_result.selected_id else None
        _persist_match(
            db,
            tenant_id=document.tenant_id,
            document_id=document.id,
            entity_type="product",
            line_index=idx,
            result=product_result,
            product_id=product_uuid,
            supplier_id=supplier_uuid,
        )
        line_matches.append({"line_index": idx, **_result_payload(product_result)})

    block = {
        "resolved_at": datetime.now(UTC).isoformat(),
        "supplier": _result_payload(supplier_result),
        "line_items": line_matches,
    }
    merged = dict(payload)
    merged["entity_matching"] = block
    if supplier_result.status.value in {"ambiguous", "conflict", "unmatched", "out_of_catalog"}:
        merged["needs_review"] = True
    elif any(r["status"] in {"ambiguous", "conflict", "unmatched", "out_of_catalog"} for r in line_matches):
        merged["needs_review"] = True
    try:
        from prism_intelligence.calibration import assess_approval_readiness

        readiness = assess_approval_readiness(merged)
        merged["approval_readiness"] = {
            "ready_for_approval_without_correction": readiness.ready_for_approval_without_correction,
            "requires_human_intervention": readiness.requires_human_intervention,
            "reasons": readiness.reasons,
            "low_confidence_fields": readiness.low_confidence_fields,
            "entity_blockers": readiness.entity_blockers,
        }
        merged["intervention_required"] = readiness.requires_human_intervention
        if readiness.requires_human_intervention:
            merged["needs_review"] = True
    except Exception:  # noqa: BLE001
        pass
    document.review_payload = merged
    try:
        from prism_api.services.reconciliation import invalidate_reconciliation_for_document

        invalidate_reconciliation_for_document(db, document.id, document.tenant_id)
        from prism_api.services.approval_invalidation import invalidate_approvals_for_document

        invalidate_approvals_for_document(db, document.id, document.tenant_id)
    except Exception:  # noqa: BLE001
        pass
    db.commit()
    return block