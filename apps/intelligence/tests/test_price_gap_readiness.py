import pytest

from prism_intelligence.calibration import assess_reconciliation_readiness


@pytest.mark.parametrize("outcome", ["passed", "warning"])
def test_price_discrepancy_blocks_automatic_readiness(outcome: str):
    block = {"outcome": outcome, "critical_exception_count": 0, "exception_reasons": ["price_discrepancy"]}
    assert "reconciliation_price_discrepancy" in assess_reconciliation_readiness(block)


def test_partial_delivery_warning_is_unaffected():
    block = {"outcome": "warning", "critical_exception_count": 0, "exception_reasons": ["quantity_discrepancy"]}
    assert assess_reconciliation_readiness(block) == []
