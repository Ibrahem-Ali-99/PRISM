"""Pure data types for reconciliation (engine input/output)."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from enum import Enum


class ReconciliationOutcome(str, Enum):
    PASSED = "passed"
    WARNING = "warning"
    BLOCKED = "blocked"
    INSUFFICIENT_INFO = "insufficient_information"


class ExceptionReason(str, Enum):
    MISSING_PO = "missing_purchase_order"
    MISSING_RECEIPT = "missing_goods_receipt"
    SUPPLIER_MISMATCH = "supplier_mismatch"
    PRODUCT_MISMATCH = "product_mismatch"
    PO_LINE_UNMATCHED = "po_line_unmatched"
    QUANTITY_DISCREPANCY = "quantity_discrepancy"
    PRICE_DISCREPANCY = "price_discrepancy"
    CURRENCY_MISMATCH = "currency_mismatch"
    TAX_MISMATCH = "tax_mismatch"
    TOTAL_MISMATCH = "total_mismatch"
    DUPLICATE_INVOICE = "duplicate_invoice"
    OVERBILLING = "overbilling"
    UOM_MISMATCH = "uom_mismatch"
    ENTITY_AMBIGUOUS = "entity_match_ambiguous"
    ENTITY_UNMATCHED = "entity_match_unmatched"
    EXTRACTION_ERROR = "critical_extraction_error"
    UNSUPPORTED_SCENARIO = "unsupported_scenario"
    POLICY_WARNING = "policy_warning"


@dataclass
class TolerancePolicyConfig:
    quantity_abs_tolerance: Decimal = Decimal("0")
    quantity_pct_tolerance: Decimal = Decimal("0")
    unit_price_abs_tolerance: Decimal = Decimal("0.01")
    unit_price_pct_tolerance: Decimal = Decimal("0.01")
    line_amount_abs_tolerance: Decimal = Decimal("0.05")
    header_total_abs_tolerance: Decimal = Decimal("0.10")
    policy_version: int = 1


@dataclass
class PurchaseOrderLineSnapshot:
    id: str
    product_id: str
    sequence: int
    ordered_qty: Decimal
    received_qty: Decimal
    previously_invoiced_qty: Decimal
    unit_price: Decimal
    uom_code: str
    currency: str
    discount_pct: Decimal = Decimal("0")
    line_subtotal: Decimal = Decimal("0")


@dataclass
class GoodsReceiptLineSnapshot:
    id: str
    product_id: str
    po_line_id: str | None
    received_qty: Decimal
    returned_qty: Decimal = Decimal("0")
    uom_code: str = "ea"


@dataclass
class InvoiceLineSnapshot:
    id: str
    line_index: int
    product_id: str | None
    po_line_id: str | None
    description: str
    quantity: Decimal
    unit_price: Decimal
    uom_code: str | None
    line_subtotal: Decimal
    tax_amount: Decimal = Decimal("0")
    discount_amount: Decimal = Decimal("0")
    freight_amount: Decimal = Decimal("0")
    entity_match_status: str | None = None


@dataclass
class InvoiceSnapshot:
    id: str
    supplier_id: str
    invoice_number: str
    currency: str
    po_reference: str | None
    lines: list[InvoiceLineSnapshot]
    subtotal: Decimal
    tax_total: Decimal
    freight_total: Decimal = Decimal("0")
    grand_total: Decimal = Decimal("0")
    duplicate_of_invoice_id: str | None = None
    extraction_has_critical_error: bool = False


@dataclass
class PurchaseOrderSnapshot:
    id: str
    supplier_id: str
    name: str
    currency: str
    lines: list[PurchaseOrderLineSnapshot]


@dataclass
class GoodsReceiptSnapshot:
    id: str
    supplier_id: str
    po_id: str
    lines: list[GoodsReceiptLineSnapshot]


@dataclass
class ReconciliationContext:
    invoice: InvoiceSnapshot
    purchase_order: PurchaseOrderSnapshot | None
    goods_receipts: list[GoodsReceiptSnapshot]
    policy: TolerancePolicyConfig
    other_invoiced_qty_by_po_line: dict[str, Decimal] = field(default_factory=dict)


@dataclass
class ReconciliationExceptionRecord:
    reason: ExceptionReason
    severity: str
    message: str
    line_index: int | None = None
    expected: dict | None = None
    observed: dict | None = None
    evidence: dict | None = None


@dataclass
class ReconciliationLineResult:
    line_index: int
    invoice_line_id: str
    po_line_id: str | None
    product_id: str | None
    ordered_qty: Decimal | None
    received_qty: Decimal | None
    previously_invoiced_qty: Decimal | None
    invoiced_qty: Decimal
    remaining_qty: Decimal | None
    unit_price_invoice: Decimal
    unit_price_po: Decimal | None
    outcome: ReconciliationOutcome
    exceptions: list[ReconciliationExceptionRecord] = field(default_factory=list)


@dataclass
class ReconciliationResult:
    outcome: ReconciliationOutcome
    line_results: list[ReconciliationLineResult]
    exceptions: list[ReconciliationExceptionRecord]
    summary: dict = field(default_factory=dict)