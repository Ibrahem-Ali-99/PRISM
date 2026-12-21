from prism_intelligence.field_confidence import score_field_value
from prism_intelligence.representation import ConfidenceBasis, FieldValue, SourceRef


def test_deterministic_text_scores_above_llm_cap():
    det = FieldValue(
        raw="Acme Supplies LLC",
        normalized="acme supplies llc",
        confidence_basis=ConfidenceBasis.DETERMINISTIC_TEXT,
    )
    llm = FieldValue(
        raw="Acme Supplies LLC",
        normalized="acme supplies llc",
        confidence_basis=ConfidenceBasis.LLM_UNVERIFIED,
    )
    assert score_field_value(det) >= 0.88
    assert score_field_value(llm) <= 0.62


def test_validation_failed_caps_score():
    fv = FieldValue(
        raw="wrong",
        normalized="wrong",
        confidence_basis=ConfidenceBasis.DETERMINISTIC_TEXT,
        validation_errors=["not_found_in_source_text"],
    )
    assert score_field_value(fv) <= 0.35