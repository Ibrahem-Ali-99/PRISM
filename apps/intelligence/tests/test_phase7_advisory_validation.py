from prism_intelligence.calibration import assess_approval_readiness


def _invoice_base() -> dict:
    return {
        "document_type": "invoice",
        "fields": {
            "vendor": {
                "value": "Acme Supplies LLC",
                "confidence": 0.92,
                "confidence_basis": "deterministic_text_match",
                "source": {"provider": "pdfplumber", "text_excerpt": "Acme Supplies LLC"},
            },
            "invoice_number": {
                "value": "INV-1",
                "confidence": 0.9,
                "confidence_basis": "regex_parse",
                "source": {"provider": "pdfplumber", "text_excerpt": "INV-1"},
            },
            "document_date": {
                "value": "2026-01-01",
                "confidence": 0.88,
                "confidence_basis": "regex_parse",
                "source": {"provider": "pdfplumber", "text_excerpt": "2026-01-01"},
            },
            "subtotal": {
                "value": "90.00",
                "confidence": 0.82,
                "confidence_basis": "table_parse",
                "source": {"provider": "pdfplumber", "text_excerpt": "90.00"},
            },
            "tax": {
                "value": "10.00",
                "confidence": 0.82,
                "confidence_basis": "table_parse",
                "source": {"provider": "pdfplumber", "text_excerpt": "10.00"},
            },
            "total": {
                "value": "105.00",
                "confidence": 0.9,
                "confidence_basis": "deterministic_text_match",
                "source": {"provider": "pdfplumber", "text_excerpt": "Amount Due 105.00"},
            },
        },
        "line_items": [{"sku": "A", "qty": 1, "unit_price": 90, "line_total": 90}],
        "validation_errors": [
            "financial_totals_inconsistent",
            "line_items_plus_tax_vs_total_mismatch",
        ],
        "entity_matching": {
            "supplier": {"status": "confident", "auto_matched": True, "confidence": 0.97},
            "line_items": [],
        },
    }


def test_unexplained_line_rollup_remains_blocking():
    payload = _invoice_base()
    payload["fields"]["total"] = {
        "value": "100.00",
        "confidence": 0.9,
        "confidence_basis": "deterministic_text_match",
        "source": {"provider": "pdfplumber", "text_excerpt": "Amount Due 100.00"},
    }
    payload["validation_errors"] = ["line_items_plus_tax_vs_total_mismatch"]
    r = assess_approval_readiness(payload, min_critical_confidence=0.75)
    assert r.requires_human_intervention
    assert any("validation:line_items_plus_tax_vs_total_mismatch" in x for x in r.reasons)


def test_explained_line_rollup_suffix_does_not_block():
    payload = _invoice_base()
    payload["validation_errors"] = ["line_items_plus_tax_vs_total_mismatch:explained_by_freight"]
    r = assess_approval_readiness(payload, min_critical_confidence=0.75)
    assert r.ready_for_approval_without_correction


def test_financial_totals_inconsistent_still_blocks_even_with_high_conf_total():
    payload = _invoice_base()
    r = assess_approval_readiness(payload, min_critical_confidence=0.75)
    assert r.requires_human_intervention
    assert any("validation:financial_totals_inconsistent" in x for x in r.reasons)