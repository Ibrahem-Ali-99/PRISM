"""Approvals recorded before the line checks existed must not reach the ERP."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from prism_api.models import ApprovalStatus, ReconciliationRunStatus, SupplierInvoice, TolerancePolicy
from prism_api.services.erp_sync_guard import revalidate_before_erp_sync


class _StoredSync:
    """An approved, successful run for a stored invoice that has no lines."""

    def __init__(self) -> None:
        self.invoice = SupplierInvoice(
            tenant_id="t", currency="USD", subtotal=175, tax_total=0, freight_total=0, grand_total=175,
            purchase_order_id="po",
        )

    def get(self, model, _key):
        if model is SupplierInvoice:
            return self.invoice
        if model is TolerancePolicy:
            return SimpleNamespace(config={}, version=1)
        return SimpleNamespace(
            status=ApprovalStatus.APPROVED if model.__name__.endswith("Approval") else ReconciliationRunStatus.SUCCEEDED,
            reconciliation_run_id="r", tenant_id="t", tolerance_policy_id="p",
        )

    def scalars(self, _query):
        return SimpleNamespace(all=lambda: [])


def test_stored_invoice_without_lines_is_refused_before_any_erp_call():
    operation = SimpleNamespace(approval_id="a", supplier_invoice_id="i", tenant_id="t")
    with pytest.raises(ValueError, match="invoice_lines_invalid"):
        revalidate_before_erp_sync(_StoredSync(), operation=operation)
