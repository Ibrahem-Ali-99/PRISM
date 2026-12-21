"""Phase 4 E2E: approval-gated draft vendor bill with readback (local Odoo only)."""

from __future__ import annotations

import json
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps" / "api" / "src"))

from prism_api.db import SessionLocal  # noqa: E402
from prism_api.models import Tenant, User, UserRole  # noqa: E402
from prism_api.services.approval import approve_reconciliation, submit_for_approval  # noqa: E402
from prism_api.services.erp_sync_authorization import authorize_erp_sync  # noqa: E402
from prism_api.services.erp_vendor_bill import process_sync_operation  # noqa: E402
from prism_api.services.catalog_sync import run_odoo_catalog_sync  # noqa: E402
from prism_api.services.purchase_sync import run_odoo_purchase_sync  # noqa: E402
from prism_api.models import (  # noqa: E402
    DocumentEntityMatch,
    MatchResolutionStatus,
    SupplierInvoice,
    SupplierInvoiceLine,
)
from sqlalchemy import delete  # noqa: E402
from prism_api.services.reconciliation import (  # noqa: E402
    ensure_default_tolerance_policy,
    materialize_supplier_invoice_from_document,
    reconcile_document,
    run_reconciliation,
)
from prism_api.models import Document, PurchaseOrder, PurchaseOrderLine  # noqa: E402
from sqlalchemy import select  # noqa: E402

OUT = ROOT / "experiments" / "output" / "phase4_e2e_odoo.json"


def main() -> None:
    db = SessionLocal()
    tenant = db.scalar(select(Tenant).where(Tenant.name == "Prism Demo Corp"))
    if not tenant:
        tenant = db.scalar(select(Tenant).limit(1))
    if not tenant:
        raise SystemExit("no_tenant")
    admin = db.scalar(select(User).where(User.tenant_id == tenant.id, User.role == UserRole.ADMIN))
    reviewer = db.scalar(select(User).where(User.tenant_id == tenant.id, User.role == UserRole.REVIEWER))
    if not admin or not reviewer:
        raise SystemExit("need_admin_and_reviewer")
    doc = db.scalar(select(Document).where(Document.tenant_id == tenant.id, Document.is_sample.is_(True)))
    if not doc:
        raise SystemExit("no_sample_document")
    run_odoo_catalog_sync(db, tenant.id)
    run_odoo_purchase_sync(db, tenant.id)
    ensure_default_tolerance_policy(db, tenant.id)
    from prism_api.services.entity_resolution import resolve_document_entities

    po = db.scalar(select(PurchaseOrder).where(PurchaseOrder.tenant_id == tenant.id))
    pol = db.scalar(select(PurchaseOrderLine).where(PurchaseOrderLine.tenant_id == tenant.id))
    if pol:
        pol.previously_invoiced_qty = 0
        db.add(pol)
    if po and pol and doc.review_payload:
        rp = dict(doc.review_payload)
        fields = dict(rp.get("fields") or {})
        fields["po_reference"] = {"value": po.name}
        fields["invoice_number"] = {"value": f"E2E-{uuid.uuid4().hex[:8]}"}
        qty = str(pol.received_qty or pol.ordered_qty)
        price = str(pol.unit_price)
        subtotal = str(float(qty) * float(price))
        fields["total_due"] = {"value": subtotal}
        fields["tax_total"] = {"value": "0"}
        rp["fields"] = fields
        rp["line_items"] = [
            {
                "description": "PO matched line",
                "quantity": qty,
                "unit_price": price,
            }
        ]
        rp["needs_review"] = False
        doc.review_payload = rp
        db.add(doc)
        db.commit()
    resolve_document_entities(db, doc)
    db.flush()
    if pol:
        em = db.scalar(
            select(DocumentEntityMatch).where(
                DocumentEntityMatch.document_id == doc.id,
                DocumentEntityMatch.entity_type == "product",
                DocumentEntityMatch.line_index == 0,
            )
        )
        if em and (em.status != MatchResolutionStatus.CONFIDENT or not em.selected_product_id):
            em.status = MatchResolutionStatus.CONFIDENT
            em.selected_product_id = pol.product_id
            em.auto_matched = False
            em.payload = {**(em.payload or {}), "manual_e2e": True}
    db.commit()
    run = reconcile_document(db, doc.id, tenant.id)
    db.commit()
    if not run:
        raise SystemExit("recon_failed")
    sub = submit_for_approval(
        db,
        tenant_id=tenant.id,
        reconciliation_run_id=run.id,
        reviewer_user_id=reviewer.id,
        reviewer_role=UserRole.REVIEWER,
    )
    db.commit()
    approval, op = approve_reconciliation(
        db,
        tenant_id=tenant.id,
        approval_id=sub.id,
        approver_user_id=admin.id,
        approver_role=UserRole.ADMIN,
    )
    db.commit()
    authorize_erp_sync(
        db,
        tenant_id=tenant.id,
        operation_id=op.id,
        actor_user_id=admin.id,
        actor_role=UserRole.ADMIN,
    )
    db.commit()
    process_sync_operation(db, op.id, tenant.id)
    db.commit()
    report = {
        "approval_id": str(approval.id),
        "erp_operation_id": str(op.id),
        "erp_external_id": op.erp_external_id,
        "readback": op.readback_payload,
        "status": op.status.value,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()