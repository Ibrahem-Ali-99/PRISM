"""Read-only sync of vendor bills and billed quantities from Odoo."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from prism_api.models import CatalogSupplier, PurchaseOrderLine, SupplierInvoice
from prism_api.services.odoo_client import OdooClient


def sync_vendor_bills_from_odoo(db: Session, tenant_id: UUID) -> dict:
    client = OdooClient.from_settings()
    client.connect()
    seen = 0
    upserted = 0
    bills = client.search_read(
        "account.move",
        [["move_type", "=", "in_invoice"], ["state", "in", ["draft", "posted"]]],
        ["name", "ref", "partner_id", "state", "amount_total", "currency_id", "invoice_line_ids"],
        limit=500,
    )
    for bill in bills:
        seen += 1
        bill["_ext"] = client.external_id("account.move", int(bill["id"]))
        partner = bill.get("partner_id") or [None, ""]
        if not partner[0]:
            continue
        partner_ext = client.external_id("res.partner", partner[0])
        supplier = db.scalar(
            select(CatalogSupplier).where(
                CatalogSupplier.tenant_id == tenant_id,
                CatalogSupplier.erp_external_id == partner_ext,
            )
        )
        if not supplier:
            continue
        ref = bill.get("ref") or bill.get("name") or ""
        existing = db.scalar(
            select(SupplierInvoice).where(
                SupplierInvoice.tenant_id == tenant_id,
                SupplierInvoice.erp_external_id == bill["_ext"],
            )
        )
        currency = (bill.get("currency_id") or [None, "USD"])[1][:3] if bill.get("currency_id") else "USD"
        total = Decimal(str(bill.get("amount_total") or 0))
        if existing:
            existing.grand_total = total
            existing.invoice_number = ref
            existing.currency = currency.upper()
        else:
            db.add(
                SupplierInvoice(
                    tenant_id=tenant_id,
                    supplier_id=supplier.id,
                    invoice_number=ref,
                    currency=currency.upper(),
                    grand_total=total,
                    subtotal=total,
                    erp_external_id=bill["_ext"],
                    snapshot_version=1,
                )
            )
            upserted += 1

    po_lines = db.scalars(select(PurchaseOrderLine).where(PurchaseOrderLine.tenant_id == tenant_id)).all()
    for pol in po_lines:
        seen += 1
        odoo_id = int(pol.erp_external_id.split(":")[-1])
        rows = client.execute_kw(
            "purchase.order.line",
            "read",
            [[odoo_id]],
            {"fields": ["qty_invoiced", "qty_received"]},
            allow_write=False,
        )
        if rows:
            pol.previously_invoiced_qty = Decimal(str(rows[0].get("qty_invoiced") or 0))
            pol.received_qty = Decimal(str(rows[0].get("qty_received") or pol.received_qty))

    credit_notes = client.search_read(
        "account.move",
        [["move_type", "=", "in_refund"], ["state", "in", ["draft", "posted"]]],
        ["name", "ref", "partner_id", "state"],
        limit=200,
    )
    return {
        "bills_seen": len(bills),
        "bills_upserted": upserted,
        "credit_notes_seen": len(credit_notes),
        "po_lines_refreshed": len(po_lines),
        "synced_at": datetime.now(UTC).isoformat(),
    }