"""Read-only purchase order / receipt sync from Odoo (no invoice posting)."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from prism_api.models import (
    CatalogProduct,
    CatalogSupplier,
    GoodsReceipt,
    GoodsReceiptLine,
    PurchaseOrder,
    PurchaseOrderLine,
    PurchaseOrderState,
    PurchaseSyncRun,
    PurchaseSyncStatus,
)
from prism_api.services.odoo_client import OdooClient


def _map_po_state(state: str) -> PurchaseOrderState:
    if state in {"purchase", "done"}:
        return PurchaseOrderState.DONE if state == "done" else PurchaseOrderState.OPEN
    if state == "cancel":
        return PurchaseOrderState.CANCELLED
    return PurchaseOrderState.DRAFT


def _supplier_for_partner(db: Session, tenant_id: UUID, partner_ext: str) -> CatalogSupplier | None:
    return db.scalar(
        select(CatalogSupplier).where(
            CatalogSupplier.tenant_id == tenant_id,
            CatalogSupplier.erp_external_id == partner_ext,
        )
    )


def _product_for_row(
    db: Session, tenant_id: UUID, product_m2o: list | False, client: OdooClient
) -> CatalogProduct | None:
    if not product_m2o:
        return None
    prod_id = product_m2o[0]
    ext = client.external_id("product.product", prod_id)
    return db.scalar(
        select(CatalogProduct).where(
            CatalogProduct.tenant_id == tenant_id,
            CatalogProduct.erp_external_id == ext,
        )
    )


def run_odoo_purchase_sync(db: Session, tenant_id: UUID) -> PurchaseSyncRun:
    run = PurchaseSyncRun(tenant_id=tenant_id, source="odoo", status=PurchaseSyncStatus.RUNNING, started_at=datetime.now(UTC))
    db.add(run)
    db.commit()
    db.refresh(run)

    client = OdooClient.from_settings()
    seen = 0
    upserted = 0
    details: dict[str, int] = {}
    synced_at = datetime.now(UTC)

    try:
        client.connect()
        po_rows = client.search_read(
            "purchase.order",
            [("state", "in", ["purchase", "done"])],
            [
                "name",
                "partner_id",
                "currency_id",
                "state",
                "order_line",
            ],
            limit=500,
        )
        details["purchase.order"] = len(po_rows)
        for po_row in po_rows:
            po_row["_ext"] = client.external_id("purchase.order", int(po_row["id"]))
            seen += 1
            partner = po_row.get("partner_id") or [None, ""]
            partner_ext = client.external_id("res.partner", partner[0]) if partner[0] else None
            if not partner_ext:
                continue
            supplier = _supplier_for_partner(db, tenant_id, partner_ext)
            if not supplier:
                continue
            po_ext = po_row["_ext"]
            currency = (po_row.get("currency_id") or [None, "USD"])[1][:3].upper() if po_row.get("currency_id") else "USD"
            po = db.scalar(
                select(PurchaseOrder).where(PurchaseOrder.tenant_id == tenant_id, PurchaseOrder.erp_external_id == po_ext)
            )
            version = (po.snapshot_version + 1) if po else 1
            if po:
                po.name = po_row["name"]
                po.currency = currency
                po.state = _map_po_state(po_row.get("state", "purchase"))
                po.supplier_id = supplier.id
                po.erp_freshness_at = synced_at
                po.snapshot_version = version
            else:
                po = PurchaseOrder(
                    tenant_id=tenant_id,
                    supplier_id=supplier.id,
                    name=po_row["name"],
                    currency=currency,
                    state=_map_po_state(po_row.get("state", "purchase")),
                    erp_external_id=po_ext,
                    snapshot_version=version,
                    erp_freshness_at=synced_at,
                )
                db.add(po)
                upserted += 1
            db.flush()

            line_ids = po_row.get("order_line") or []
            if line_ids:
                lines = client.search_read(
                    "purchase.order.line",
                    [("id", "in", line_ids)],
                    ["product_id", "product_qty", "qty_received", "qty_invoiced", "price_unit", "product_uom", "sequence"],
                )
                for ln in lines:
                    ln["_ext"] = client.external_id("purchase.order.line", int(ln["id"]))
                    seen += 1
                    product = _product_for_row(db, tenant_id, ln.get("product_id"), client)
                    if not product:
                        continue
                    ln_ext = ln["_ext"]
                    pol = db.scalar(
                        select(PurchaseOrderLine).where(
                            PurchaseOrderLine.tenant_id == tenant_id,
                            PurchaseOrderLine.erp_external_id == ln_ext,
                        )
                    )
                    uom = (ln.get("product_uom") or [None, "EA"])[1] if ln.get("product_uom") else "EA"
                    qty = Decimal(str(ln.get("product_qty") or 0))
                    if pol:
                        pol.ordered_qty = qty
                        pol.received_qty = Decimal(str(ln.get("qty_received") or 0))
                        pol.previously_invoiced_qty = Decimal(str(ln.get("qty_invoiced") or 0))
                        pol.unit_price = Decimal(str(ln.get("price_unit") or 0))
                        pol.uom_code = uom[:40]
                        pol.snapshot_version = version
                    else:
                        db.add(
                            PurchaseOrderLine(
                                tenant_id=tenant_id,
                                purchase_order_id=po.id,
                                product_id=product.id,
                                sequence=int(ln.get("sequence") or 0),
                                ordered_qty=qty,
                                received_qty=Decimal(str(ln.get("qty_received") or 0)),
                                previously_invoiced_qty=Decimal(str(ln.get("qty_invoiced") or 0)),
                                unit_price=Decimal(str(ln.get("price_unit") or 0)),
                                uom_code=uom[:40],
                                erp_external_id=ln_ext,
                                snapshot_version=version,
                                line_subtotal=qty * Decimal(str(ln.get("price_unit") or 0)),
                            )
                        )
                        upserted += 1

        pickings = client.search_read(
            "stock.picking",
            [("state", "=", "done"), ("picking_type_code", "=", "incoming")],
            ["name", "partner_id", "origin", "move_ids_without_package"],
            limit=500,
        )
        details["stock.picking"] = len(pickings)
        for pk in pickings:
            pk["_ext"] = client.external_id("stock.picking", int(pk["id"]))
            seen += 1
            origin = pk.get("origin") or ""
            po = db.scalar(select(PurchaseOrder).where(PurchaseOrder.tenant_id == tenant_id, PurchaseOrder.name == origin))
            if not po:
                continue
            gr_ext = pk["_ext"]
            gr = db.scalar(
                select(GoodsReceipt).where(GoodsReceipt.tenant_id == tenant_id, GoodsReceipt.erp_external_id == gr_ext)
            )
            version = (gr.snapshot_version + 1) if gr else 1
            if gr:
                gr.name = pk["name"]
                gr.snapshot_version = version
                gr.erp_freshness_at = synced_at
            else:
                gr = GoodsReceipt(
                    tenant_id=tenant_id,
                    supplier_id=po.supplier_id,
                    purchase_order_id=po.id,
                    name=pk["name"],
                    erp_external_id=gr_ext,
                    snapshot_version=version,
                    erp_freshness_at=synced_at,
                )
                db.add(gr)
                upserted += 1
            db.flush()

            move_ids = pk.get("move_ids_without_package") or []
            if move_ids:
                moves = client.search_read(
                    "stock.move",
                    [("id", "in", move_ids)],
                    ["product_id", "product_uom_qty", "purchase_line_id"],
                )
                for mv in moves:
                    mv["_ext"] = client.external_id("stock.move", int(mv["id"]))
                    seen += 1
                    product = _product_for_row(db, tenant_id, mv.get("product_id"), client)
                    if not product:
                        continue
                    mv_ext = mv["_ext"]
                    pol_id = None
                    pol_m2o = mv.get("purchase_line_id")
                    if pol_m2o:
                        pol_ext = client.external_id("purchase.order.line", pol_m2o[0])
                        pol = db.scalar(
                            select(PurchaseOrderLine).where(
                                PurchaseOrderLine.tenant_id == tenant_id,
                                PurchaseOrderLine.erp_external_id == pol_ext,
                            )
                        )
                        pol_id = pol.id if pol else None
                    grl = db.scalar(
                        select(GoodsReceiptLine).where(
                            GoodsReceiptLine.tenant_id == tenant_id,
                            GoodsReceiptLine.erp_external_id == mv_ext,
                        )
                    )
                    qty = Decimal(str(mv.get("product_uom_qty") or 0))
                    if grl:
                        grl.received_qty = qty
                        grl.snapshot_version = version
                    else:
                        db.add(
                            GoodsReceiptLine(
                                tenant_id=tenant_id,
                                goods_receipt_id=gr.id,
                                purchase_order_line_id=pol_id,
                                product_id=product.id,
                                received_qty=qty,
                                erp_external_id=mv_ext,
                                snapshot_version=version,
                            )
                        )
                        upserted += 1

        run.status = PurchaseSyncStatus.SUCCEEDED
        run.records_seen = seen
        run.records_upserted = upserted
        run.details = details
        run.finished_at = datetime.now(UTC)
        db.commit()
        db.refresh(run)
        return run
    except Exception as exc:  # noqa: BLE001
        run.status = PurchaseSyncStatus.FAILED
        run.error_message = repr(exc)
        run.finished_at = datetime.now(UTC)
        run.details = details
        db.commit()
        db.refresh(run)
        return run