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