from prism_intelligence.evaluation import score_document


def test_missing_gt_field_not_counted_as_true_positive() -> None:
    truth = {"document_type": "invoice", "vendor": "Acme", "invoice_number": "INV-1", "total": "10.00"}
    pred = {"document_type": "invoice", "fields": {"vendor": {"value": "Wrong"}, "invoice_number": {"value": "INV-1"}, "total": {"value": "10.00"}}}
    score = score_document(doc_id="x", pred=pred, truth=truth, failed=False, latency_ms=1)
    assert score.critical.tp >= 1
    assert score.critical.fn >= 1


def test_failed_document_penalizes_fields() -> None:
    truth = {"document_type": "invoice", "vendor": "Acme", "total": "10.00", "line_items": [{"sku": "A", "qty": 1, "unit_price": 10, "line_total": 10}]}
    pred: dict = {}
    score = score_document(doc_id="x", pred=pred, truth=truth, failed=True, latency_ms=1)
    assert score.critical.fn >= 2
    assert score.line_cell.fn >= 1