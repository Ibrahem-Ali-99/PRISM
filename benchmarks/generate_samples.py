"""Generate synthetic PDF fixtures for extraction experiments."""

from __future__ import annotations

import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

SAMPLES_DIR = Path(__file__).resolve().parent / "samples"
META_PATH = SAMPLES_DIR / "manifest.json"

INVOICE_TEXT = """
PRISM SYNTHETIC INVOICE
Vendor: Acme Supplies LLC
Invoice #: INV-2026-0042
Date: 2026-03-15
PO Reference: PO-7781

Line items:
1. Widget A  Qty 10  Unit $12.50  Total $125.00
2. Widget B  Qty 5   Unit $8.00   Total $40.00

Subtotal: $165.00
Tax (8%): $13.20
Total Due: $178.20 USD
""".strip()


def _write_text_pdf(path: Path, body: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    c = canvas.Canvas(str(path), pagesize=letter)
    width, height = letter
    y = height - 72
    for line in body.splitlines():
        c.drawString(72, y, line[:95])
        y -= 14
        if y < 72:
            c.showPage()
            y = height - 72
    c.save()


def _write_text_png(path: Path, body: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    img = Image.new("RGB", (1240, 1754), color="white")
    draw = ImageDraw.Draw(img)
    font = ImageFont.load_default()
    y = 80
    for line in body.splitlines():
        draw.text((80, y), line[:95], fill="black", font=font)
        y += 22
    img.save(path, format="PNG")


def main() -> None:
    text_pdf = SAMPLES_DIR / "synthetic_invoice_text.pdf"
    _write_text_pdf(text_pdf, INVOICE_TEXT)
    text_png = SAMPLES_DIR / "synthetic_invoice_scan.png"
    _write_text_png(text_png, INVOICE_TEXT)

    manifest = {
        "documents": [
            {
                "path": "synthetic_invoice_text.pdf",
                "type": "native_text_pdf",
                "ground_truth": {
                    "vendor": "Acme Supplies LLC",
                    "invoice_number": "INV-2026-0042",
                    "po_reference": "PO-7781",
                    "total_due": "178.20",
                    "currency": "USD",
                },
            },
            {
                "path": "synthetic_invoice_scan.png",
                "type": "synthetic_scan_png",
                "ground_truth": {
                    "vendor": "Acme Supplies LLC",
                    "invoice_number": "INV-2026-0042",
                    "po_reference": "PO-7781",
                    "total_due": "178.20",
                    "currency": "USD",
                },
            },
        ]
    }
    META_PATH.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Wrote {text_pdf} and {META_PATH}")


if __name__ == "__main__":
    main()