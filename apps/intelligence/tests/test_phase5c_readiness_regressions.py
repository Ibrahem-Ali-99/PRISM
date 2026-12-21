from prism_intelligence.calibration import assess_approval_readiness
from prism_intelligence.matching.hybrid import HybridMatcher
from prism_intelligence.matching.types import CatalogSupplier, EntityQuery


def test_degenerate_po_number_blocks_readiness():
    payload = {
        "document_type": "purchase_order",
        "fields": {
            "vendor": {
                "value": "Northwind Industrial",
                "confidence": 0.9,
                "confidence_basis": "deterministic_text_match",
                "source": {"provider": "tesseract", "text_excerpt": "Northwind Industrial"},
            },
            "document_number": {
                "value": ".",
                "confidence": 0.9,
                "confidence_basis": "deterministic_text_match",
                "source": {"provider": "tesseract", "text_excerpt": "."},
            },
            "po_reference": {
                "value": "PO-5",
                "confidence": 0.9,
                "confidence_basis": "deterministic_text_match",
                "source": {"provider": "tesseract", "text_excerpt": "PO-5"},
            },
        },
        "entity_matching": {
            "supplier": {"status": "confident", "auto_matched": True, "confidence": 0.97},
            "line_items": [],
        },
    }
    r = assess_approval_readiness(payload, min_critical_confidence=0.75)
    assert r.requires_human_intervention
    assert any("degenerate_field:document_number" in x for x in r.reasons)


def test_duplicate_supplier_alias_yields_conflict_not_auto_ready():
    shared = "Shared Wholesale Name"
    suppliers = [
        CatalogSupplier(
            id="s1", tenant_id="t1", name="Vendor Alpha", normalized_name="vendor alpha", aliases=[shared]
        ),
        CatalogSupplier(
            id="s2", tenant_id="t1", name="Vendor Beta", normalized_name="vendor beta", aliases=[shared]
        ),
    ]
    matcher = HybridMatcher(suppliers, [])
    result = matcher.match_supplier(EntityQuery(tenant_id="t1", raw_text=shared))
    assert result.status.value == "conflict"
    payload = {
        "document_type": "invoice",
        "fields": {
            "vendor": {"value": shared, "confidence": 0.9, "confidence_basis": "deterministic_text_match"},
            "invoice_number": {"value": "INV-1", "confidence": 0.9, "confidence_basis": "deterministic_text_match"},
            "total_due": {"value": "100", "confidence": 0.9, "confidence_basis": "deterministic_text_match"},
        },
        "entity_matching": {
            "supplier": {
                "status": result.status.value,
                "auto_matched": False,
                "confidence": result.confidence or 0,
            },
            "line_items": [],
        },
    }
    r = assess_approval_readiness(payload, min_critical_confidence=0.75)
    assert r.requires_human_intervention
    assert any("supplier_conflict" in x for x in r.reasons)


def test_weak_scan_defaults_to_review_required():
    payload = {
        "document_type": "invoice",
        "processing": {"scan_source": True},
        "fields": {
            "vendor": {
                "value": "Acme",
                "confidence": 0.7,
                "confidence_basis": "deterministic_text_match",
                "source": {"provider": "tesseract"},
            },
            "invoice_number": {
                "value": "X",
                "confidence": 0.7,
                "confidence_basis": "deterministic_text_match",
                "source": {"provider": "tesseract"},
            },
            "total_due": {
                "value": "10",
                "confidence": 0.7,
                "confidence_basis": "deterministic_text_match",
                "source": {"provider": "tesseract"},
            },
        },
        "line_items": [],
        "entity_matching": {
            "supplier": {"status": "confident", "auto_matched": True, "confidence": 0.97},
            "line_items": [],
        },
    }
    r = assess_approval_readiness(payload, min_critical_confidence=0.75)
    assert r.requires_human_intervention
    assert "scan_default_review_required" in r.reasons