"""The draft bill is the approved invoice, and a change after approval needs a new approval."""

# ruff: noqa: F811 — pytest fixtures are imported and then named as arguments
from __future__ import annotations

import uuid
from decimal import Decimal
from types import SimpleNamespace

import pytest
from sqlalchemy import select
from test_erp_sync_reauthorization import ctx, odoo  # noqa: F401 — shared fixtures

from prism_api.db import SessionLocal
from prism_api.models import (
    ApprovalAuditEvent,
    ApprovalStatus,
    CatalogSupplier,
    Document,
    DocumentEntityMatch,
    ErpSyncOperationStatus,
    MatchResolutionStatus,
    ProcessingJob,
    PurchaseOrderLine,
    ReconciliationApproval,
    ReconciliationRun,
    ReconciliationRunStatus,
    SupplierInvoice,
    SupplierInvoiceLine,
    User,
)
from prism_api.routers.documents import manual_entity_match, update_review
from prism_api.routers.reconciliation import run_for_invoice
from prism_api.schemas import ReviewUpdate
from prism_api.schemas_catalog import ManualMatchUpdate
from prism_api.services import approval_invalidation
from prism_workers import tasks

SUCCEEDED, PENDING, UNCERTAIN = (
    ErpSyncOperationStatus.SUCCEEDED,
    ErpSyncOperationStatus.PENDING,
    ErpSyncOperationStatus.UNCERTAIN,
)


def shape(ctx, odoo, *, po, billed, tax="0", freight="0", line_totals=None, link=True):
    """Set the order and the invoice. po: (received, price, tax ids); billed: (po line, qty, price)."""
    db = ctx.db
    invoice = db.get(SupplierInvoice, ctx.invoice_id)
    template = db.scalar(select(PurchaseOrderLine).where(PurchaseOrderLine.purchase_order_id == invoice.purchase_order_id))
    for old in db.scalars(select(SupplierInvoiceLine).where(SupplierInvoiceLine.supplier_invoice_id == invoice.id)):
        db.delete(old)
    db.flush()
    pols = []
    for received, price, taxes in po:
        odoo_id = uuid.uuid4().int % 10**9
        odoo.po_lines[odoo_id] = {"received": received, "price": price, "taxes": taxes}
        pols.append(
            PurchaseOrderLine(
                tenant_id=ctx.tenant_id,
                purchase_order_id=invoice.purchase_order_id,
                product_id=template.product_id,
                ordered_qty=received,
                received_qty=received,
                unit_price=Decimal(str(price)),
                erp_external_id=f"odoo:purchase.order.line:{odoo_id}",
            )
        )
    db.add_all(pols)
    db.flush()
    subtotal = Decimal(0)
    for index, (po_index, qty, price) in enumerate(billed):
        printed = Decimal(line_totals[index]) if line_totals else (Decimal(qty) * Decimal(price)).quantize(Decimal("0.01"))
        subtotal += printed
        db.add(
            SupplierInvoiceLine(
                tenant_id=ctx.tenant_id,
                supplier_invoice_id=invoice.id,
                line_index=index,
                purchase_order_line_id=pols[po_index].id if link else None,
                quantity=Decimal(qty),
                unit_price=Decimal(price),
                line_subtotal=printed,
            )
        )
    invoice.subtotal = subtotal
    invoice.tax_total = Decimal(tax)
    invoice.freight_total = Decimal(freight)
    invoice.grand_total = subtotal + Decimal(tax) + Decimal(freight)
    db.commit()
    return invoice


def send(ctx):
    ctx.approve()
    ctx.authorize()
    return ctx.sync()


TWO_LINES = [(10, 12.5, [1]), (4, 25.0, [1])]


@pytest.mark.parametrize(
    ("po", "billed", "tax"),
    [
        pytest.param(TWO_LINES, [(0, "10", "12.5"), (1, "4", "25")], "33.75", id="full"),
        pytest.param(TWO_LINES, [(0, "10", "12.5")], "0", id="partial"),
        pytest.param([(7, 12.5, [])], [(0, "7", "12.5")], "0", id="several-receipts"),
        pytest.param([(10, 12.5, [])], [(0, "4", "12.5")], "0", id="more-received-than-invoiced"),
        pytest.param([(10, 12.5, [1])], [(0, "10", "12.5")], "0", id="zero-tax-on-a-taxed-order"),
        pytest.param([(10, 10.0, [1])], [(0, "10", "10")], "15", id="taxed"),
        pytest.param([(3, 3.33, [1])] * 3, [(0, "1", "3.33"), (1, "1", "3.33"), (2, "1", "3.33")], "1.50",
                     id="tax-rounded-per-line"),
    ],
)
def test_bill_is_the_approved_invoice(ctx, odoo, po, billed, tax):
    invoice = shape(ctx, odoo, po=po, billed=billed, tax=tax)
    expected = (float(invoice.subtotal), float(Decimal(tax)), float(invoice.grand_total))
    assert send(ctx).status == SUCCEEDED
    bill = odoo._bill_view(1)
    assert (bill["amount_untaxed"], bill["amount_tax"], bill["amount_total"]) == expected
    lines = odoo.bills[1]["lines"]
    assert [(line["quantity"], line["price_unit"]) for line in lines] == [(float(q), float(p)) for _, q, p in billed]
    assert all(line["purchase_line_id"] in odoo.po_lines for line in lines)
    assert len(odoo.bills) == 1


@pytest.mark.parametrize(
    ("invoice", "reason"),
    [
        pytest.param({"po": [(10, 10.0, [])], "billed": [(0, "10", "10")], "tax": "7"},
                     "invoice_tax_cannot_be_mapped", id="order-has-no-tax"),
        pytest.param({"po": [(10, 10.0, [1])], "billed": [(0, "10", "10")], "tax": "10"},
                     "invoice_tax_cannot_be_mapped", id="order-tax-differs"),
        pytest.param({"po": [(10, 10.0, [])], "billed": [(0, "10", "10")], "freight": "5"},
                     "invoice_cannot_be_billed_exactly", id="freight"),
        pytest.param({"po": [(10, 10.0, [])], "billed": [(0, "10", "10")], "line_totals": ["100.03"]},
                     "invoice_cannot_be_billed_exactly", id="line-total-off"),
        pytest.param({"po": [(10, 10.0, [])], "billed": [(0, "10", "10")], "link": False},
                     "invoice_line_not_linked", id="unlinked-line"),
    ],
)
def test_invoice_that_cannot_be_reproduced_creates_no_bill(ctx, odoo, invoice, reason):
    shape(ctx, odoo, **invoice)
    with pytest.raises(RuntimeError, match=reason):
        send(ctx)
    assert odoo.bills == {}
    assert ctx.op.status == PENDING


# Three lines of 10.10 at 15%: 4.56 when each line is rounded, 4.55 when the subtotal is.
THREE_ODD_LINES = [(1, 10.1, [1])] * 3
EACH_ONCE = [(0, "1", "10.1"), (1, "1", "10.1"), (2, "1", "10.1")]


@pytest.mark.parametrize("tax", ["4.55", "4.56"], ids=["rounded-on-subtotal", "rounded-per-line"])
def test_either_way_of_rounding_tax_is_billed_exactly(ctx, odoo, tax):
    shape(ctx, odoo, po=THREE_ODD_LINES, billed=EACH_ONCE, tax=tax)
    assert send(ctx).status == SUCCEEDED
    bill = odoo._bill_view(1)
    assert (bill["amount_untaxed"], bill["amount_tax"]) == (30.3, float(tax))
    # Odoo's own figure is corrected only when it differs, on this one bill, in the create call.
    assert ("tax_totals" in odoo.bills[1]) == (tax == "4.55")
    assert odoo.writes == ["account.move.create"]


@pytest.mark.parametrize("tax", ["4.54", "4.57"])
def test_a_tax_that_neither_rounding_gives_creates_no_bill(ctx, odoo, tax):
    shape(ctx, odoo, po=THREE_ODD_LINES, billed=EACH_ONCE, tax=tax)
    with pytest.raises(RuntimeError, match="invoice_tax_cannot_be_mapped"):
        send(ctx)
    assert odoo.bills == {}


def test_rounding_is_not_corrected_across_several_taxes(ctx, odoo):
    odoo.taxes[2] = 5.0
    shape(ctx, odoo, po=[*THREE_ODD_LINES, (1, 10.0, [2])], billed=[*EACH_ONCE, (3, "1", "10")], tax="5.05")
    with pytest.raises(RuntimeError, match="invoice_tax_cannot_be_mapped"):
        send(ctx)
    assert odoo.bills == {}


def test_a_tax_correction_odoo_ignores_is_not_reported_as_success(ctx, odoo):
    shape(ctx, odoo, po=THREE_ODD_LINES, billed=EACH_ONCE, tax="4.55")
    odoo.ignore_tax_totals = True
    op = send(ctx)
    assert op.status == UNCERTAIN
    assert "tax 4.56 instead of 4.55" in op.last_error


def test_a_bill_that_reads_back_differently_is_flagged_and_never_repeated(ctx, odoo):
    shape(ctx, odoo, po=[(10, 10.0, [])], billed=[(0, "10", "10")])
    odoo.total_drift = 1.0
    op = send(ctx)
    assert op.status == UNCERTAIN
    assert op.erp_external_id == "odoo:account.move:1"
    assert "bill_does_not_match_invoice" in op.last_error
    writes = list(odoo.writes)
    assert ctx.sync().status == UNCERTAIN
    assert odoo.writes == writes
    assert len(odoo.bills) == 1


# --- changes after approval ---


def fields(subtotal: str = "1") -> dict:
    return {"vendor": {"value": "S"}, "subtotal": {"value": subtotal}, "total": {"value": subtotal}}


LINES = [{"description": "a", "qty": 1, "unit_price": 1}]


@pytest.fixture
def document(ctx):
    invoice = ctx.db.get(SupplierInvoice, ctx.invoice_id)
    doc = Document(
        tenant_id=ctx.tenant_id,
        uploaded_by=ctx.admin_id,
        filename="invoice.pdf",
        content_type="application/pdf",
        content_sha256=uuid.uuid4().hex,
        byte_size=1,
        storage_path="x",
        review_payload={"fields": fields(), "line_items": LINES},
    )
    ctx.db.add(doc)
    ctx.db.flush()
    invoice.document_id = doc.id
    ctx.db.add(
        DocumentEntityMatch(
            tenant_id=ctx.tenant_id,
            document_id=doc.id,
            entity_type="supplier",
            status=MatchResolutionStatus.MANUAL,
            selected_supplier_id=invoice.supplier_id,
            confidence=1.0,
            payload={},
        )
    )
    ctx.db.commit()
    return doc


def approved(ctx):
    approval_id = ctx.approve().id
    ctx.authorize()
    return approval_id


def status_of(ctx, approval_id):
    return ctx.db.get(ReconciliationApproval, approval_id, populate_existing=True).status


def audit(ctx, action):
    return list(
        ctx.db.scalars(
            select(ApprovalAuditEvent).where(
                ApprovalAuditEvent.tenant_id == ctx.tenant_id, ApprovalAuditEvent.action == action
            )
        )
    )


def correct(ctx, document, subtotal="2"):
    update_review(document.id, ReviewUpdate(fields=fields(subtotal), line_items=LINES),
                  ctx.db.get(User, ctx.admin_id), ctx.db)


def other_supplier(ctx):
    supplier = CatalogSupplier(tenant_id=ctx.tenant_id, name="T", normalized_name="t")
    ctx.db.add(supplier)
    ctx.db.commit()
    return supplier.id


def choose_supplier(ctx, document, supplier_id):
    manual_entity_match(document.id, ManualMatchUpdate(entity_type="supplier", supplier_id=supplier_id),
                        ctx.db.get(User, ctx.admin_id), ctx.db)


@pytest.mark.parametrize("change", ["correction", "supplier"])
def test_change_after_approval_revokes_approval_and_authorization(ctx, odoo, document, change):
    approval_id = approved(ctx)
    if change == "correction":
        correct(ctx, document)
    else:
        choose_supplier(ctx, document, other_supplier(ctx))
    assert status_of(ctx, approval_id) == ApprovalStatus.REVOKED
    assert ctx.op.sync_authorized_at is None
    assert [event.actor_user_id for event in audit(ctx, "revoked")] == [ctx.admin_id]
    runs = ctx.db.scalars(select(ReconciliationRun).where(ReconciliationRun.supplier_invoice_id == ctx.invoice_id))
    assert all(run.status == ReconciliationRunStatus.STALE for run in runs)
    with pytest.raises(PermissionError):
        ctx.sync()
    assert odoo.bills == {}


def test_an_edit_that_changes_nothing_does_not_revoke(ctx, odoo, document):
    choose_supplier(ctx, document, ctx.db.get(SupplierInvoice, ctx.invoice_id).supplier_id)
    approval_id = approved(ctx)
    correct(ctx, document, subtotal="1")
    choose_supplier(ctx, document, ctx.db.get(SupplierInvoice, ctx.invoice_id).supplier_id)
    assert status_of(ctx, approval_id) == ApprovalStatus.APPROVED
    assert ctx.sync().status == SUCCEEDED


def test_a_manual_match_replaces_the_earlier_one(ctx, document):
    chosen = other_supplier(ctx)
    choose_supplier(ctx, document, chosen)
    rows = ctx.db.scalars(select(DocumentEntityMatch).where(DocumentEntityMatch.document_id == document.id)).all()
    assert [row.selected_supplier_id for row in rows] == [chosen]


def test_reconciling_by_invoice_uses_the_corrected_document(ctx, document):
    correct(ctx, document, subtotal="2")
    run_for_invoice(ctx.invoice_id, ctx.db.get(User, ctx.admin_id), ctx.db)
    assert ctx.db.get(SupplierInvoice, ctx.invoice_id, populate_existing=True).subtotal == 2


def test_failed_reprocessing_revokes_the_approval(ctx, document, monkeypatch):
    approval_id = approved(ctx)
    job = ProcessingJob(tenant_id=ctx.tenant_id, document_id=document.id)
    ctx.db.add(job)
    ctx.db.commit()

    def unreadable(_path):
        raise ValueError("unreadable")

    monkeypatch.setattr(tasks, "run_hybrid_extraction", unreadable)
    with pytest.raises(ValueError, match="unreadable"):
        tasks.process_document(str(job.id))
    assert status_of(ctx, approval_id) == ApprovalStatus.REVOKED


def edit_invoice_behind_prism(invoice_id):
    with SessionLocal() as db:
        line = db.scalar(select(SupplierInvoiceLine).where(SupplierInvoiceLine.supplier_invoice_id == invoice_id))
        line.description = "changed"
        db.commit()


@pytest.mark.parametrize("when", ["before-the-worker", "before-the-write"])
def test_worker_refuses_an_invoice_that_no_longer_matches(ctx, odoo, when):
    approved(ctx)
    if when == "before-the-worker":
        edit_invoice_behind_prism(ctx.invoice_id)
    else:
        odoo.hooks["res.users.read"] = lambda: edit_invoice_behind_prism(ctx.invoice_id)
    with pytest.raises(PermissionError, match="approval_does_not_match_invoice"):
        ctx.sync()
    assert odoo.bills == {}
    assert ctx.op.status == PENDING


def test_worker_refuses_a_document_edited_without_revocation(ctx, odoo, document):
    approved(ctx)
    ctx.db.get(Document, document.id).review_payload = {"fields": fields("9"), "line_items": LINES}
    ctx.db.commit()
    with pytest.raises(PermissionError, match="approval_does_not_match_invoice"):
        ctx.sync()
    assert odoo.bills == {}


def test_worker_refuses_after_a_revocation_that_could_not_be_saved(ctx, odoo, document, monkeypatch):
    approval_id = approved(ctx)

    def broken(*_args, **_kwargs):
        raise RuntimeError("revocation_boom")

    monkeypatch.setattr(approval_invalidation, "invalidate_approvals_for_invoice", broken)
    with pytest.raises(approval_invalidation.ApprovalRevocationFailed):
        correct(ctx, document)
    assert status_of(ctx, approval_id) == ApprovalStatus.APPROVED  # it really could not be revoked
    with pytest.raises(PermissionError, match="approval_does_not_match_invoice"):
        ctx.sync()
    assert odoo.bills == {}


def test_change_after_sending_is_recorded_and_the_bill_left_alone(ctx, odoo, document):
    approved(ctx)
    ctx.sync()
    writes, bill = list(odoo.writes), SimpleNamespace(**odoo.bills[1])
    correct(ctx, document)
    assert ctx.op.status == SUCCEEDED
    assert ctx.sync().status == SUCCEEDED
    assert odoo.writes == writes
    assert odoo.bills[1] == vars(bill)
    [event] = audit(ctx, "document_changed_after_send")
    assert event.details["erp_external_id"] == "odoo:account.move:1"
