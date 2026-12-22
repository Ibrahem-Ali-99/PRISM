from prism_intelligence.extractors.deterministic import extract_fields_from_text, extract_footer_amounts
from prism_intelligence.extractors.ocr_text_normalize import normalize_ocr_plaintext


def test_d7_commercial_invoice_ocr_normalize():
    raw = (
        "COMME RIAL INVOICE\nSuppiner 07 Ages Alloys Gmbh\ntue Onte 2026-0208\n"
        "Wramce Numer 07 INV0000 03\nCustomer PO 07 O-0000\n"
        "Subecte! USD 7903\nSoles Tax 652\nAmount Que 85 62\n"
    )
    norm = normalize_ocr_plaintext(raw)
    fields = extract_fields_from_text(norm, provider="tesseract")
    assert fields["invoice_number"].normalized == "D7-INV-0000-03"
    assert fields["subtotal"].normalized == "79.03"
    assert fields["total"].normalized == "85.62"


def test_tax_ocr_scale_uses_subtotal_context():
    text = "Subtotal 306.80\nTax (8%): $2454\nTotal Due 331.34\n"
    fields = extract_footer_amounts(text, provider="tesseract")
    assert fields["tax"].normalized == "24.54"
    assert "derived_tax" in (fields["tax"].source.text_excerpt or "")