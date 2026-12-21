from prism_intelligence.calibration import assess_approval_readiness, assess_extraction_readiness


def test_low_confidence_blocks_auto_readiness():
    payload = {
        "document_type": "invoice",
        "fields": {
            "vendor": {
                "value": "Acme",
                "confidence": 0.5,
                "confidence_basis": "llm_unverified",
                "source": {"provider": "ollama_vision", "text_excerpt": "Vendor: Acme"},
            },
            "invoice_number": {
                "value": "INV-1",
                "confidence": 0.95,
                "confidence_basis": "deterministic_text_match",
                "source": {"provider": "pdfplumber", "text_excerpt": "INV-1"},
            },
            "document_date": {
                "value": "2026-01-01",
                "confidence": 0.95,
                "confidence_basis": "deterministic_text_match",
                "source": {"provider": "pdfplumber", "text_excerpt": "2026-01-01"},
            },
            "subtotal": {
                "value": "90.00",
                "confidence": 0.95,
                "confidence_basis": "deterministic_text_match",
                "source": {"provider": "pdfplumber", "text_excerpt": "90.00"},
            },
            "tax": {
                "value": "10.00",
                "confidence": 0.95,
                "confidence_basis": "deterministic_text_match",
                "source": {"provider": "pdfplumber", "text_excerpt": "10.00"},
            },
            "total": {
                "value": "100.00",
                "confidence": 0.99,
                "confidence_basis": "deterministic_text_match",
                "source": {"provider": "pdfplumber", "text_excerpt": "100.00"},
            },
        },
        "line_items": [],
    }
    r = assess_extraction_readiness(payload, min_critical_confidence=0.75)
    assert r.requires_human_intervention
    assert any("vendor" in reason or "llm_unverified" in reason for reason in r.reasons)


def test_entity_blockers_surface_in_approval_readiness():
    payload = {
        "document_type": "invoice",
        "fields": {
            "vendor": {"value": "Acme", "confidence": 0.95, "confidence_basis": "deterministic_text_match"},
            "invoice_number": {"value": "INV-1", "confidence": 0.95, "confidence_basis": "deterministic_text_match"},
            "document_date": {"value": "2026-01-01", "confidence": 0.95, "confidence_basis": "deterministic_text_match"},
            "subtotal": {"value": "9.00", "confidence": 0.95, "confidence_basis": "deterministic_text_match"},
            "tax": {"value": "1.00", "confidence": 0.95, "confidence_basis": "deterministic_text_match"},
            "total": {"value": "10.00", "confidence": 0.95, "confidence_basis": "deterministic_text_match"},
        },
        "entity_matching": {"supplier": {"status": "ambiguous", "auto_matched": False}, "line_items": []},
    }
    r = assess_approval_readiness(payload)
    assert r.requires_human_intervention
    assert any("supplier" in b for b in r.entity_blockers)