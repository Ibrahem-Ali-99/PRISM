from decimal import Decimal

from prism_intelligence.financial_consistency import explain_rollup_gap, line_extended_sum, recover_money_fields
from prism_intelligence.representation import (
    ConfidenceBasis,
    DocumentType,
    FieldValue,
    LineItem,
    ProcessingMetadata,
    SourceRef,
    UnifiedDocumentRepresentation,
)
from prism_intelligence.validation import validate_representation


def _fv(amount: str) -> FieldValue:
    return FieldValue(raw=amount, normalized=amount, confidence=0.9,
                      confidence_basis=ConfidenceBasis.REGEX_PARSE, source=SourceRef(provider="t"))


def test_recover_subtotal_tax_pair_for_consistent_total():
    text = "Subtotal 100.00\nTax 8.00\nGrand Total 108.00\n"
    fields = {
        "total": FieldValue(
            raw="108.00",
            normalized="108.00",
            confidence=0.9,
            confidence_basis=ConfidenceBasis.DETERMINISTIC_TEXT,
            source=SourceRef(provider="pdfplumber", text_excerpt="Grand Total 108.00"),
        )
    }
    out, lines, meta = recover_money_fields(fields, [], text, provider="test")
    assert out["subtotal"].normalized == "100.00"
    assert out["tax"].normalized == "8.00"
    assert "subtotal_tax_pair_for_total" in meta["actions"]


def test_printed_unit_price_is_never_rewritten_to_fit_the_line_total():
    """A misread quantity must stay visibly inconsistent, not be hidden by a derived unit price."""
    from prism_intelligence.financial_consistency import normalize_line_item_math

    [line] = normalize_line_item_math(
        [LineItem(sku="SKU-1", quantity=5.0, unit_price=12.5, line_total=125.0, confidence=0.8,
                  confidence_basis=ConfidenceBasis.OCR_LAYOUT, source=SourceRef(provider="ocr"))]
    )
    assert (line.quantity, line.unit_price, line.line_total) == (5.0, 12.5, 125.0)


def test_subtotal_is_never_derived_from_the_extracted_lines():
    """Partial lines must not supply the subtotal they are later checked against."""
    lines = [LineItem(sku="SKU-1", quantity=1.0, unit_price=29.5, line_total=29.5, confidence=0.8,
                      confidence_basis=ConfidenceBasis.OCR_LAYOUT, source=SourceRef(provider="ocr"))]
    out, _, _ = recover_money_fields({}, lines, "SKU-1 1 29.50 29.50\nAmount Due 120.81\n", provider="test")
    assert "subtotal" not in out


def test_explain_freight_gap():
    exp = explain_rollup_gap(
        line_sum=Decimal("100.00"),
        subtotal=Decimal("100.00"),
        tax=Decimal("8.00"),
        total=Decimal("118.00"),
        discount=None,
        freight=Decimal("10.00"),
    )
    assert exp == "explained_by_freight"

def test_balanced_header_does_not_excuse_lines_that_miss_the_subtotal():
    """Subtotal + tax = total says nothing about whether every line was extracted."""
    doc = UnifiedDocumentRepresentation(
        document_type=DocumentType.INVOICE,
        classification_confidence=0.9,
        fields={"subtotal": _fv("125.00"), "tax": _fv("10.00"), "total": _fv("135.00")},
        line_items=[LineItem(sku="SKU-1", quantity=8.0, unit_price=12.5, line_total=100.0, confidence=0.8,
                             confidence_basis=ConfidenceBasis.OCR_LAYOUT, source=SourceRef(provider="ocr"))],
        processing=ProcessingMetadata(provider="t", rollup_explanation="rounding_only"),
    )
    assert "line_items_vs_subtotal_mismatch" in validate_representation(doc).validation_errors
