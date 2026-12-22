from __future__ import annotations

from decimal import Decimal, InvalidOperation

from prism_intelligence.representation import DocumentType, FieldValue, LineItem, UnifiedDocumentRepresentation

REQUIRED_BY_TYPE: dict[DocumentType, list[str]] = {
    DocumentType.INVOICE: ["vendor", "invoice_number", "total"],
    DocumentType.PURCHASE_ORDER: ["vendor", "po_reference", "document_number"],
    DocumentType.GOODS_RECEIPT: ["vendor", "document_number"],
    DocumentType.UNKNOWN: [],
    DocumentType.AMBIGUOUS: [],
}


def _amount(val: str | None) -> Decimal | None:
    if not val:
        return None
    try:
        return Decimal(val.replace(",", ""))
    except InvalidOperation:
        return None


def validate_representation(doc: UnifiedDocumentRepresentation) -> UnifiedDocumentRepresentation:
    blocking: list[str] = []
    advisory: list[str] = []
    required = REQUIRED_BY_TYPE.get(doc.document_type, [])
    for name in required:
        fv = doc.fields.get(name)
        if not fv or not (fv.raw or fv.normalized):
            blocking.append(f"missing_required_field:{name}")
            if fv:
                fv.validation_errors.append("required_missing")

    subtotal = _amount(doc.fields.get("subtotal", FieldValue()).normalized)
    tax = _amount(doc.fields.get("tax", FieldValue()).normalized)
    total = _amount(doc.fields.get("total", FieldValue()).normalized)

    if subtotal is not None and tax is not None and total is not None:
        if abs((subtotal + tax) - total) > Decimal("0.05"):
            blocking.append("financial_totals_inconsistent")

    line_sum = Decimal("0")
    line_count = 0
    for row in doc.line_items:
        if row.unit_price is not None and row.quantity is not None:
            line_sum += Decimal(str(row.unit_price)) * Decimal(str(row.quantity))
            line_count += 1
            if row.line_total is not None:
                expected = Decimal(str(row.unit_price)) * Decimal(str(row.quantity))
                if abs(expected - Decimal(str(row.line_total))) > Decimal("0.06"):
                    blocking.append(f"line_internal_inconsistent:{line_count}")
    explanation = doc.processing.rollup_explanation
    if line_count > 0:
        if subtotal is not None and abs(line_sum - subtotal) > Decimal("0.15"):
            # No footer explanation accounts for this gap: discount and freight sit outside the subtotal.
            blocking.append("line_items_vs_subtotal_mismatch")
        elif total is not None and subtotal is None and abs(line_sum - total) > Decimal("2.00"):
            err = "line_items_vs_total_mismatch"
            if explanation:
                advisory.append(f"{err}:{explanation}")
            else:
                blocking.append(err)
        elif (
            total is not None
            and subtotal is not None
            and tax is not None
            and abs((line_sum + tax) - total) > Decimal("2.50")
        ):
            err = "line_items_plus_tax_vs_total_mismatch"
            if explanation:
                advisory.append(f"{err}:{explanation}")
            else:
                blocking.append(err)

    for row in doc.line_items:
        if row.confidence_basis.value == "llm_unverified":
            advisory.append("line_item_llm_unverified")

    from prism_intelligence.field_confidence import enrich_representation_confidence

    enrich_representation_confidence(doc)

    critical_llm = any(
        fv.confidence_basis.value == "llm_unverified"
        for name, fv in doc.fields.items()
        if name in required and (fv.raw or fv.normalized)
    )
    if critical_llm:
        blocking.append("critical_field_llm_unverified")

    doc.validation_errors = list(dict.fromkeys(blocking + advisory + doc.validation_errors))
    doc.needs_review = bool(blocking) or doc.document_type in {DocumentType.UNKNOWN, DocumentType.AMBIGUOUS}
    return doc