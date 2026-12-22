"""Draw one synthetic preview PDF per recorded showcase document, from that document's recorded data."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "apps" / "web" / "public" / "showcase" / "fixtures"
SNAPSHOT = FIXTURES / "snapshot.json"
OUT = ROOT / "apps" / "web" / "public" / "showcase" / "previews"
DEFAULT = "default_invoice.pdf"

HEADER_FIELDS = [
    ("vendor", "Vendor"),
    ("invoice_number", "Invoice #"),
    ("document_date", "Date"),
    ("po_reference", "PO reference"),
]
TOTAL_FIELDS = [("subtotal", "Subtotal"), ("tax", "Tax"), ("tax_total", "Tax"), ("total_due", "Total due")]


def _text(value: object) -> str:
    """Print a recorded value as it is; a character the recording could not decode is shown as such."""
    text = str(value)
    return "(unreadable)" if "\ufffd" in text else text


def _draw(path: Path, payload: dict, note: str | None) -> dict[str, dict]:
    """Write the PDF and return the drawn region of each header and total field."""
    width, height = A4
    pdf = canvas.Canvas(str(path), pagesize=A4, invariant=1)
    fields = payload.get("fields") or {}
    regions: dict[str, dict] = {}
    y = height - 70

    def line(text: str, x: float = 56, size: int = 11, bold: bool = False) -> None:
        pdf.setFont("Helvetica-Bold" if bold else "Helvetica", size)
        pdf.drawString(x, y, text)

    def field(key: str, label: str, x: float) -> bool:
        value = (fields.get(key) or {}).get("value")
        if value in (None, ""):
            return False
        text = f"{label}: {_text(value)}"
        line(text, x)
        regions[key] = {
            "page": 1,
            "bbox": {"x0": x, "y0": round(height - y - 11), "x1": round(x + pdf.stringWidth(text, "Helvetica", 11)),
                     "y1": round(height - y + 3)},
        }
        return True

    line("SYNTHETIC DEMONSTRATION INVOICE - NOT A REAL DOCUMENT", size=12, bold=True)
    y -= 30
    for key, label in HEADER_FIELDS:
        if field(key, label, 56):
            y -= 18
    rows = payload.get("line_items") or []
    if rows:
        y -= 14
        for title, x in (("Item", 56), ("Qty", 340), ("Unit price", 400), ("Line total", 480)):
            line(title, x, bold=True)
        y -= 18
        for row in rows:
            quantity = row.get("qty", row.get("quantity"))
            item = " ".join(_text(row[k]) for k in ("sku", "description") if row.get(k))
            line(item)
            line(f"{float(quantity):g}", 340)
            line(f"{float(row['unit_price']):.2f}", 400)
            line(f"{float(quantity) * float(row['unit_price']):.2f}", 480)
            y -= 18
    y -= 14
    for key, label in TOTAL_FIELDS:
        if field(key, label, 360):
            y -= 18
    if note:
        y -= 20
        line(note, size=10)
    pdf.save()
    return regions


def _note(document: dict, payload: dict) -> str | None:
    if document.get("status") == "duplicate":
        return "Duplicate upload, stopped before extraction. No invoice data was recorded."
    if not payload.get("fields"):
        return f"No invoice data was recorded for this document (status: {document.get('status')})."
    if not payload.get("line_items"):
        return "Line items were not captured in this recording."
    return None


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for old in OUT.iterdir():
        if old.suffix in {".pdf", ".png"}:
            old.unlink()

    snapshot = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    responses = snapshot["responses"]
    _draw(OUT / DEFAULT, {}, "No preview was recorded for this document.")
    manifest = {"__default_pdf": DEFAULT, "__default_image": DEFAULT}

    for item in responses["GET /api/v1/documents"]["body"]["items"]:
        detail = (responses.get(f"GET /api/v1/documents/{item['id']}") or {}).get("body") or {}
        payload = detail.get("review_payload") or item.get("review_payload") or {}
        name = f"{item['id']}.pdf"
        regions = _draw(OUT / name, payload, _note(item, payload))
        manifest[item["id"]] = name
        # Point recorded source regions at where this preview draws the field.
        for key, source in regions.items():
            field = (payload.get("fields") or {}).get(key)
            if isinstance(field, dict) and (field.get("source") or {}).get("bbox"):
                field["source"] = {**field["source"], **source}

    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    SNAPSHOT.write_text(json.dumps(snapshot, indent=2), encoding="utf-8")
    (FIXTURES / "manifest.json").write_text(
        json.dumps(
            {
                "snapshot_sha256": hashlib.sha256(SNAPSHOT.read_bytes()).hexdigest(),
                "scrubbed_for_public": True,
                "note": "No live API, ERP writes, or real customer data.",
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(json.dumps({"previews_dir": str(OUT), "documents": len(manifest) - 2}, indent=2))


if __name__ == "__main__":
    main()
