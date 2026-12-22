from prism_intelligence.extractors.deterministic import extract_fields_from_text, extract_line_items
from prism_intelligence.extractors.pdfplumber_text_normalize import normalize_pdfplumber_text
from prism_intelligence.extractors.table_lines import extract_tabular_text_lines


def test_pdfplumber_n_delimiter_tab_invoice():
    raw = (
        "TAX INVOICE\nVendor: P8 Test\nInvoice No.n2027.0003.004\n"
        "SKUnQtynUnitnAmount\nP8-03-0n8n6.76n54.08\n"
    )
    norm = normalize_pdfplumber_text(raw)
    fields = extract_fields_from_text(norm, provider="pdfplumber")
    assert fields["invoice_number"].normalized == "2027.0003.004"
    tabs = extract_tabular_text_lines(norm, provider="pdfplumber")
    assert len(tabs) == 1
    assert tabs[0].sku == "P8-03-0"