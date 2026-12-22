"""Deterministic three-way invoice / PO / receipt reconciliation."""

from __future__ import annotations

from decimal import Decimal

from prism_intelligence.reconciliation.money import money_delta, quantize_money
from prism_intelligence.reconciliation.types import (
    ExceptionReason,
    GoodsReceiptLineSnapshot,
    InvoiceSnapshot,
    PurchaseOrderLineSnapshot,
    ReconciliationContext,
    ReconciliationExceptionRecord,
    ReconciliationLineResult,
    ReconciliationOutcome,
    ReconciliationResult,
    TolerancePolicyConfig,
)


def _qty_within_tolerance(expected: Decimal, observed: Decimal, policy: TolerancePolicyConfig) -> bool:
    delta = abs(observed - expected)
    if delta <= policy.quantity_abs_tolerance:
        return True
    if expected == 0:
        return observed == 0
    pct = delta / abs(expected)
    return pct <= policy.quantity_pct_tolerance


def _price_within_tolerance(expected: Decimal, observed: Decimal, policy: TolerancePolicyConfig) -> bool:
    delta = abs(observed - expected)
    if delta <= policy.unit_price_abs_tolerance:
        return True
    if expected == 0:
        return observed == 0
    pct = delta / abs(expected)
    return pct <= policy.unit_price_pct_tolerance


def _amount_within_tolerance(expected: Decimal, observed: Decimal, policy: TolerancePolicyConfig, *, header: bool = False) -> bool:
    tol = policy.header_total_abs_tolerance if header else policy.line_amount_abs_tolerance
    return abs(observed - expected) <= tol


def _aggregate_received(
    po_line_id: str, receipts: list, po_line: PurchaseOrderLineSnapshot | None
) -> Decimal:
    total = Decimal("0")
    for gr in receipts:
        for ln in gr.lines:
            if ln.po_line_id == po_line_id:
                total += ln.received_qty - ln.returned_qty
    if total > 0:
        return total
    if po_line is not None:
        return po_line.received_qty
    return Decimal("0")


def line_integrity_exceptions(
    inv: InvoiceSnapshot, policy: TolerancePolicyConfig
) -> list[ReconciliationExceptionRecord]:
    """Fail closed when the lines and header cannot both be right: missing, partial or misread extraction.

    Uses only the invoice itself, so it can also be re-run on stored invoices before an ERP write.
    """

    def _critical(reason: ExceptionReason, message: str, line_index: int | None = None):
        return ReconciliationExceptionRecord(
            reason=reason, severity="critical", message=message, line_index=line_index
        )

    found: list[ReconciliationExceptionRecord] = []
    if not inv.lines:
        found.append(_critical(ExceptionReason.EXTRACTION_ERROR, "Invoice has no line items to reconcile"))
    for il in inv.lines:
        if il.quantity <= 0 or il.unit_price < 0:
            found.append(
                _critical(ExceptionReason.EXTRACTION_ERROR, "Line quantity or unit price is missing or invalid",
                          il.line_index)
            )
        elif not _amount_within_tolerance(il.quantity * il.unit_price, il.line_subtotal, policy):
            found.append(
                _critical(ExceptionReason.TOTAL_MISMATCH, "Quantity times unit price differs from the line total",
                          il.line_index)
            )
    if inv.lines:
        lines_total = quantize_money(sum((il.line_subtotal for il in inv.lines), Decimal("0")), inv.currency)
        if not _amount_within_tolerance(lines_total, inv.subtotal, policy, header=True):
            found.append(
                _critical(ExceptionReason.TOTAL_MISMATCH, "Invoice lines do not add up to the invoice subtotal")
            )
    computed_grand = quantize_money(inv.subtotal + inv.tax_total + inv.freight_total, inv.currency)
    if not _amount_within_tolerance(computed_grand, inv.grand_total, policy, header=True):
        found.append(
            _critical(ExceptionReason.TOTAL_MISMATCH, "Grand total does not match subtotal + tax + freight")
        )
    return found


class ThreeWayReconciliationEngine:
    """All financial comparisons use Decimal — no LLM involvement."""

    def reconcile(self, ctx: ReconciliationContext) -> ReconciliationResult:
        inv = ctx.invoice
        policy = ctx.policy
        global_exc: list[ReconciliationExceptionRecord] = []
        line_results: list[ReconciliationLineResult] = []

        if inv.extraction_has_critical_error:
            global_exc.append(
                ReconciliationExceptionRecord(
                    reason=ExceptionReason.EXTRACTION_ERROR,
                    severity="critical",
                    message="Critical extraction errors present on invoice",
                )
            )
            return ReconciliationResult(
                outcome=ReconciliationOutcome.BLOCKED,
                line_results=[],
                exceptions=global_exc,
            )

        if inv.duplicate_of_invoice_id:
            global_exc.append(
                ReconciliationExceptionRecord(
                    reason=ExceptionReason.DUPLICATE_INVOICE,
                    severity="critical",
                    message="Duplicate supplier invoice detected",
                    observed={"duplicate_of": inv.duplicate_of_invoice_id},
                )
            )
            return ReconciliationResult(
                outcome=ReconciliationOutcome.BLOCKED,
                line_results=[],
                exceptions=global_exc,
            )

        po = ctx.purchase_order
        if not po:
            global_exc.append(
                ReconciliationExceptionRecord(
                    reason=ExceptionReason.MISSING_PO,
                    severity="critical",
                    message="Purchase order reference missing or not found",
                )
            )
            return ReconciliationResult(
                outcome=ReconciliationOutcome.INSUFFICIENT_INFO,
                line_results=[],
                exceptions=global_exc,
            )

        if po.supplier_id != inv.supplier_id:
            global_exc.append(
                ReconciliationExceptionRecord(
                    reason=ExceptionReason.SUPPLIER_MISMATCH,
                    severity="critical",
                    message="Invoice supplier does not match purchase order",
                    expected={"supplier_id": po.supplier_id},
                    observed={"supplier_id": inv.supplier_id},
                )
            )

        if po.currency.upper() != inv.currency.upper():
            global_exc.append(
                ReconciliationExceptionRecord(
                    reason=ExceptionReason.CURRENCY_MISMATCH,
                    severity="critical",
                    message="Invoice currency differs from PO currency",
                    expected={"currency": po.currency},
                    observed={"currency": inv.currency},
                )
            )

        po_lines_by_id = {ln.id: ln for ln in po.lines}
        po_lines_by_product = {}
        for ln in po.lines:
            po_lines_by_product.setdefault(ln.product_id, []).append(ln)

        for il in inv.lines:
            line_exc: list[ReconciliationExceptionRecord] = []
            outcome = ReconciliationOutcome.PASSED

            if il.entity_match_status in {"ambiguous", "conflict"}:
                line_exc.append(
                    ReconciliationExceptionRecord(
                        reason=ExceptionReason.ENTITY_AMBIGUOUS,
                        severity="critical",
                        message="Ambiguous or conflicting product entity match",
                        line_index=il.line_index,
                    )
                )
                outcome = ReconciliationOutcome.BLOCKED
            elif il.entity_match_status in {"unmatched", "out_of_catalog"}:
                line_exc.append(
                    ReconciliationExceptionRecord(
                        reason=ExceptionReason.ENTITY_UNMATCHED,
                        severity="critical",
                        message="Invoice line product not matched to catalog",
                        line_index=il.line_index,
                    )
                )
                outcome = ReconciliationOutcome.BLOCKED

            po_line: PurchaseOrderLineSnapshot | None = None
            if il.po_line_id and il.po_line_id in po_lines_by_id:
                po_line = po_lines_by_id[il.po_line_id]
            elif il.product_id and il.product_id in po_lines_by_product:
                candidates = po_lines_by_product[il.product_id]
                po_line = candidates[0] if len(candidates) == 1 else None
                if len(candidates) > 1:
                    line_exc.append(
                        ReconciliationExceptionRecord(
                            reason=ExceptionReason.PO_LINE_UNMATCHED,
                            severity="critical",
                            message="Multiple PO lines for product — manual allocation required",
                            line_index=il.line_index,
                        )
                    )
                    outcome = ReconciliationOutcome.BLOCKED

            if not po_line:
                line_exc.append(
                    ReconciliationExceptionRecord(
                        reason=ExceptionReason.PO_LINE_UNMATCHED,
                        severity="critical",
                        message="Invoice line not linked to a purchase order line",
                        line_index=il.line_index,
                    )
                )
                outcome = ReconciliationOutcome.BLOCKED
            else:
                if il.product_id and il.product_id != po_line.product_id:
                    line_exc.append(
                        ReconciliationExceptionRecord(
                            reason=ExceptionReason.PRODUCT_MISMATCH,
                            severity="critical",
                            message="Invoice product does not match PO line product",
                            line_index=il.line_index,
                        )
                    )
                    outcome = ReconciliationOutcome.BLOCKED

                if il.uom_code and po_line.uom_code:
                    if il.uom_code.lower() not in {po_line.uom_code.lower(), "ea", "each"} and po_line.uom_code.lower() not in {
                        il.uom_code.lower(),
                        "ea",
                        "each",
                    }:
                        line_exc.append(
                            ReconciliationExceptionRecord(
                                reason=ExceptionReason.UOM_MISMATCH,
                                severity="critical",
                                message="Unit of measure mismatch",
                                line_index=il.line_index,
                            )
                        )
                        outcome = ReconciliationOutcome.BLOCKED

                received = _aggregate_received(po_line.id, ctx.goods_receipts, po_line)
                prev = po_line.previously_invoiced_qty + ctx.other_invoiced_qty_by_po_line.get(po_line.id, Decimal("0"))
                remaining = max(Decimal("0"), received - prev)
                cumulative = prev + il.quantity

                if cumulative > po_line.ordered_qty + policy.quantity_abs_tolerance:
                    line_exc.append(
                        ReconciliationExceptionRecord(
                            reason=ExceptionReason.OVERBILLING,
                            severity="critical",
                            message="Cumulative invoiced quantity exceeds ordered quantity",
                            line_index=il.line_index,
                            expected={"ordered_qty": str(po_line.ordered_qty), "max_billable": str(received)},
                            observed={"cumulative_invoiced": str(cumulative)},
                        )
                    )
                    outcome = ReconciliationOutcome.BLOCKED
                elif il.quantity > remaining and not _qty_within_tolerance(remaining, il.quantity, policy):
                    line_exc.append(
                        ReconciliationExceptionRecord(
                            reason=ExceptionReason.OVERBILLING,
                            severity="critical",
                            message="Invoice quantity exceeds remaining receivable quantity",
                            line_index=il.line_index,
                            expected={"remaining_qty": str(remaining)},
                            observed={"invoiced_qty": str(il.quantity)},
                        )
                    )
                    outcome = ReconciliationOutcome.BLOCKED
                elif il.quantity > received and not _qty_within_tolerance(received, il.quantity, policy):
                    sev = "critical" if il.quantity > received else "high"
                    line_exc.append(
                        ReconciliationExceptionRecord(
                            reason=ExceptionReason.QUANTITY_DISCREPANCY,
                            severity=sev,
                            message="Invoiced quantity exceeds received quantity",
                            line_index=il.line_index,
                            expected={"received_qty": str(received)},
                            observed={"invoiced_qty": str(il.quantity)},
                        )
                    )
                    if il.quantity > received:
                        outcome = ReconciliationOutcome.BLOCKED
                    elif outcome == ReconciliationOutcome.PASSED:
                        outcome = ReconciliationOutcome.WARNING

                if (
                    not _qty_within_tolerance(po_line.ordered_qty, il.quantity, policy)
                    and not _qty_within_tolerance(received, il.quantity, policy)
                    and il.quantity <= received
                ):
                    line_exc.append(
                        ReconciliationExceptionRecord(
                            reason=ExceptionReason.QUANTITY_DISCREPANCY,
                            severity="medium",
                            message="Invoice quantity differs from ordered quantity (partial delivery)",
                            line_index=il.line_index,
                            expected={"ordered_qty": str(po_line.ordered_qty)},
                            observed={"invoiced_qty": str(il.quantity)},
                        )
                    )
                    if outcome == ReconciliationOutcome.PASSED:
                        outcome = ReconciliationOutcome.WARNING

                if not _price_within_tolerance(po_line.unit_price, il.unit_price, policy):
                    line_exc.append(
                        ReconciliationExceptionRecord(
                            reason=ExceptionReason.PRICE_DISCREPANCY,
                            severity="high",
                            message="Unit price differs from PO",
                            line_index=il.line_index,
                            expected={"unit_price": str(po_line.unit_price)},
                            observed={"unit_price": str(il.unit_price)},
                        )
                    )
                    if outcome == ReconciliationOutcome.PASSED:
                        outcome = ReconciliationOutcome.WARNING

                expected_line = quantize_money(po_line.unit_price * il.quantity * (1 - po_line.discount_pct / 100), inv.currency)
                if not _amount_within_tolerance(expected_line, il.line_subtotal, policy):
                    line_exc.append(
                        ReconciliationExceptionRecord(
                            reason=ExceptionReason.PRICE_DISCREPANCY,
                            severity="medium",
                            message="Line subtotal differs from PO-derived expectation",
                            line_index=il.line_index,
                            expected={"line_subtotal": str(expected_line)},
                            observed={"line_subtotal": str(il.line_subtotal)},
                        )
                    )
                    if outcome == ReconciliationOutcome.PASSED:
                        outcome = ReconciliationOutcome.WARNING

            line_results.append(
                ReconciliationLineResult(
                    line_index=il.line_index,
                    invoice_line_id=il.id,
                    po_line_id=po_line.id if po_line else il.po_line_id,
                    product_id=il.product_id,
                    ordered_qty=po_line.ordered_qty if po_line else None,
                    received_qty=_aggregate_received(po_line.id, ctx.goods_receipts, po_line) if po_line else None,
                    previously_invoiced_qty=(
                        (po_line.previously_invoiced_qty + ctx.other_invoiced_qty_by_po_line.get(po_line.id, Decimal("0")))
                        if po_line
                        else None
                    ),
                    invoiced_qty=il.quantity,
                    remaining_qty=(
                        max(
                            Decimal("0"),
                            _aggregate_received(po_line.id, ctx.goods_receipts, po_line)
                            - po_line.previously_invoiced_qty
                            - ctx.other_invoiced_qty_by_po_line.get(po_line.id, Decimal("0")),
                        )
                        if po_line
                        else None
                    ),
                    unit_price_invoice=il.unit_price,
                    unit_price_po=po_line.unit_price if po_line else None,
                    outcome=outcome,
                    exceptions=line_exc,
                )
            )
            global_exc.extend(line_exc)

        expected_subtotal = sum(
            (lr.unit_price_po or lr.unit_price_invoice) * lr.invoiced_qty for lr in line_results if lr.unit_price_po
        )
        if line_results and not _amount_within_tolerance(
            quantize_money(expected_subtotal, inv.currency), inv.subtotal, policy, header=False
        ):
            global_exc.append(
                ReconciliationExceptionRecord(
                    reason=ExceptionReason.TOTAL_MISMATCH,
                    severity="medium",
                    message="Invoice subtotal diverges from PO-priced lines",
                    expected={"subtotal": str(quantize_money(expected_subtotal, inv.currency))},
                    observed={"subtotal": str(inv.subtotal)},
                )
            )

        tax_expected = quantize_money(inv.subtotal * Decimal("0") + inv.tax_total, inv.currency)
        if inv.tax_total < 0:
            global_exc.append(
                ReconciliationExceptionRecord(
                    reason=ExceptionReason.TAX_MISMATCH,
                    severity="critical",
                    message="Invalid tax total on invoice",
                    observed={"tax_total": str(inv.tax_total)},
                )
            )

        global_exc.extend(line_integrity_exceptions(inv, policy))

        if any(e.severity == "critical" for e in global_exc) or any(
            e.reason in {ExceptionReason.SUPPLIER_MISMATCH, ExceptionReason.CURRENCY_MISMATCH} for e in global_exc
        ):
            overall = ReconciliationOutcome.BLOCKED
        elif any(lr.outcome == ReconciliationOutcome.BLOCKED for lr in line_results):
            overall = ReconciliationOutcome.BLOCKED
        elif any(lr.outcome == ReconciliationOutcome.WARNING for lr in line_results) or any(
            e.severity in {"high", "medium"} for e in global_exc
        ):
            overall = ReconciliationOutcome.WARNING
        elif not ctx.goods_receipts:
            global_exc.append(
                ReconciliationExceptionRecord(
                    reason=ExceptionReason.MISSING_RECEIPT,
                    severity="high",
                    message="No goods receipt on file for three-way validation",
                )
            )
            overall = ReconciliationOutcome.WARNING
        else:
            overall = ReconciliationOutcome.PASSED

        return ReconciliationResult(
            outcome=overall,
            line_results=line_results,
            exceptions=global_exc,
            summary={
                "invoice_id": inv.id,
                "po_id": po.id,
                "currency": inv.currency,
                "line_count": len(line_results),
                "critical_exceptions": sum(1 for e in global_exc if e.severity == "critical"),
                "tax_observed": str(tax_expected),
                "subtotal_delta": str(money_delta(inv.subtotal, quantize_money(expected_subtotal, inv.currency), inv.currency)),
            },
        )