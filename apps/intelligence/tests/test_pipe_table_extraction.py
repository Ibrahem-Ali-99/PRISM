import pytest
from prism_intelligence.extractors.deterministic import extract_line_items


def test_pipe_delimited_line_table_parsed():
    text = """
Description | SKU | Qty | Unit | Amount
Widget one part | C5-01-00 | 2 | $11.20 | $22.40
Assembly module | C5-01-01 | 3 | $12.50 | $37.50
"""
    items = extract_line_items(text, provider="test")
    assert len(items) == 2
    assert items[0].sku == "C5-01-00"
    assert items[0].quantity == 2
    assert items[0].line_total == 22.40


@pytest.mark.parametrize(
    ("layout", "printed", "expected"),
    [
        (layout, printed, expected)
        for layout in ("pipe", "ocr_pipe", "p5b")
        for printed, expected in (("7", 7), ("99", 99), ("100", 100), ("223", 223), ("1500", 1500), ("2.23", 2.23))
    ],
)
def test_quantity_is_read_as_printed(layout, printed, expected):
    text = {
        "pipe": f"Widget | C5-01-00 | {printed} | $11.20 | $22.40",
        "ocr_pipe": f"| D7-01-02 | {printed} | $11.20 $22.40 |",
        "p5b": f"P5B-01-00 Widget {printed} $11.20 $22.40",
    }[layout]
    [item] = extract_line_items(text, provider="test")
    assert item.quantity == expected
    assert (item.unit_price, item.line_total) == (11.20, 22.40)
