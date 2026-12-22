from prism_intelligence.calibration import assess_extraction_readiness


def _invoice_payload(**extra_fields):
    base = {
        "document_type": "invoice",
        "fields": {
            "vendor": {
                "value": "Acme",
                "confidence": 0.9,
                "confidence_basis": "deterministic_text_match",
                "source": {"provider": "pdfplumber", "text_excerpt": "Vendor: Acme"},
            },
            "invoice_number": {
                "value": "INV-1",
                "confidence": 0.9,
                "confidence_basis": "deterministic_text_match",
                "source": {"provider": "pdfplumber", "text_excerpt": "INV-1"},
            },
            "document_date": {
                "value": "2026-01-01",
                "confidence": 0.9,
                "confidence_basis": "deterministic_text_match",
                "source": {"provider": "pdfplumber", "text_excerpt": "2026-01-01"},
            },
            "subtotal": {
                "value": "100.00",
                "confidence": 0.9,
                "confidence_basis": "deterministic_text_match",
                "source": {"provider": "pdfplumber", "text_excerpt": "100.00"},
            },
            "tax": {
                "value": "8.00",
                "confidence": 0.9,
                "confidence_basis": "deterministic_text_match",
                "source": {"provider": "pdfplumber", "text_excerpt": "8.00"},
            },
            "total": {
                "value": "108.00",
                "confidence": 0.9,
                "confidence_basis": "deterministic_text_match",
                "source": {"provider": "pdfplumber", "text_excerpt": "108.00"},
            },
        },
        "line_items": [{"sku": "C5-00-00", "qty": 1, "unit_price": 50, "line_total": 50}],
        "validation_errors": ["line_items_vs_subtotal_mismatch"],
    }
    base.update(extra_fields)
    return base


def test_line_subtotal_mismatch_blocks_extraction_readiness_without_explanation():
    r = assess_extraction_readiness(_invoice_payload())
    assert r.requires_human_intervention
    assert any("line_items_vs_subtotal" in x for x in r.reasons)