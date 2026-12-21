"""Phase 5C independent sealed benchmark — new seed, suppliers, layout mix (classic + pipe tables)."""

from __future__ import annotations

import hashlib
import json
import random
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

ROOT = Path(__file__).resolve().parent
SUITE_DIR = ROOT / "phase5c_sealed"
MANIFEST_PATH = SUITE_DIR / "manifest.json"

RNG = random.Random(60317)
LAYOUT_FAMILIES = 12
DOCS_PER_FAMILY = 10

SUPPLIERS = [
    "Vantage Polymers SA",
    "Lumen Data Centers",
    "Copper Creek Tooling",
    "Aster Transit Parts",
    "NexGen Laboratory Co",
    "Red Mesa Fabricators",
    "Polar Hearth Foods",
    "Signal Peak Controls",
    "Boreal Circuit Works",
    "Harborline Maritime",
    "Ironwood Agricultural",
    "Citrine Solar Ltd",
]


@dataclass
class GroundTruth:
    document_type: str
    vendor: str
    document_number: str
    invoice_number: str | None
    po_reference: str | None
    document_date: str
    currency: str
    subtotal: str
    tax: str
    total: str
    line_items: list[dict]
    layout_family: str
    table_style: str
    split: str
    flags: list[str]


def _money(v: float) -> str:
    return f"{v:.2f}"


def _build_truth(family: int, doc_idx: int) -> GroundTruth:
    vendor = SUPPLIERS[family % len(SUPPLIERS)]
    doc_type = ["invoice", "purchase_order", "goods_receipt"][doc_idx % 3]
    table_style = "pipe" if doc_idx % 2 else "classic"
    flags: list[str] = []
    if doc_idx % 3 == 0:
        flags.append("degraded_scan")
    if doc_idx % 4 == 1:
        flags.append("skewed")
    if doc_idx % 5 == 2:
        flags.append("low_dpi")
    lines = []
    subtotal = 0.0
    for li in range(2 + (doc_idx % 2)):
        qty = 2 + ((family + li) % 5)
        unit = round(11.2 + family * 0.41 + li * 0.22, 2)
        lt = round(qty * unit, 2)
        subtotal += lt
        sku = f"C5-{family:02d}-{li:02d}"
        desc = f"{vendor.split()[0]} assembly module {li + 1} — extended description line"
        lines.append({"sku": sku, "description": desc, "qty": qty, "unit_price": unit, "line_total": lt})
    tax = round(subtotal * 0.08, 2)
    total = round(subtotal + tax, 2)
    inv = f"C5-INV-{family:04d}-{doc_idx:02d}"
    po = f"C5-PO-{family:04d}"
    grn = f"C5-GRN-{family:04d}-{doc_idx:02d}"
    number = inv if doc_type == "invoice" else (po if doc_type == "purchase_order" else grn)
    return GroundTruth(
        document_type=doc_type,
        vendor=vendor,
        document_number=number,
        invoice_number=inv if doc_type == "invoice" else None,
        po_reference=po if doc_type != "goods_receipt" else None,
        document_date=f"2026-{(family % 9) + 2:02d}-{(doc_idx % 22) + 5:02d}",
        currency="USD",
        subtotal=_money(subtotal),
        tax=_money(tax),
        total=_money(total),
        line_items=lines,
        layout_family=f"c5_family_{family:02d}",
        table_style=table_style,
        split="sealed",
        flags=flags,
    )


def _render(truth: GroundTruth) -> str:
    title = {"invoice": "TAX INVOICE", "purchase_order": "PURCHASE ORDER", "goods_receipt": "GOODS RECEIPT"}[
        truth.document_type
    ]
    head = [
        title,
        f"Vendor: {truth.vendor}",
        f"Date: {truth.document_date}",
    ]
    if truth.invoice_number:
        head.append(f"Invoice No: {truth.invoice_number}")
    if truth.document_type == "purchase_order":
        head.append(f"PO Number: {truth.document_number}")
    if truth.document_type == "goods_receipt":
        head.append(f"GRN #: {truth.document_number}")
    body = head + [""]
    if truth.table_style == "pipe":
        body.append("Description | SKU | Qty | Unit | Amount")
        for row in truth.line_items:
            body.append(
                f"{row['description'][:36]} | {row['sku']} | {row['qty']} | ${row['unit_price']:.2f} | ${row['line_total']:.2f}"
            )
    else:
        body.append("Line items:")
        for i, row in enumerate(truth.line_items, 1):
            body.append(
                f"{i}. {row['sku']}  Qty {row['qty']}  Unit ${row['unit_price']:.2f}  Total ${row['line_total']:.2f}"
            )
    body.extend(["", f"Subtotal: ${truth.subtotal}", f"Tax: ${truth.tax}", f"Grand Total: ${truth.total} {truth.currency}"])
    return "\n".join(body)


def _write_pdf(path: Path, body: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    c = canvas.Canvas(str(path), pagesize=letter)
    y = letter[1] - 54
    for line in body.splitlines():
        if y < 72:
            c.showPage()
            y = letter[1] - 54
        c.drawString(42, y, line[:100])
        y -= 12
    c.save()


def _write_png(path: Path, truth: GroundTruth, body: str) -> None:
    img = Image.new("RGB", (1280, 1680), (245, 245, 242))
    draw = ImageDraw.Draw(img)
    font = ImageFont.load_default()
    y = 60
    for line in body.splitlines():
        draw.text((48, y), line[:98], fill=(15, 15, 15), font=font)
        y += 18
    if "degraded_scan" in truth.flags:
        img = ImageEnhance.Contrast(img).enhance(0.7)
        img = img.filter(ImageFilter.GaussianBlur(radius=0.9))
    if "skewed" in truth.flags:
        img = img.transform(img.size, Image.AFFINE, (1, 0.015, 0, 0, 1, 6))
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path, format="PNG")


def main() -> None:
    documents: list[dict] = []
    for family in range(LAYOUT_FAMILIES):
        for doc_idx in range(DOCS_PER_FAMILY):
            truth = _build_truth(family, doc_idx)
            digital = doc_idx % 2 == 0
            ext = "pdf" if digital else "png"
            rel = Path(truth.layout_family) / f"{truth.document_type}_{family:02d}_{doc_idx:02d}.{ext}"
            out = SUITE_DIR / rel
            body = _render(truth)
            if digital:
                _write_pdf(out, body)
            else:
                _write_png(out, truth, body)
            doc_id = hashlib.sha256(rel.as_posix().encode()).hexdigest()[:16]
            documents.append(
                {
                    "id": doc_id,
                    "path": rel.as_posix(),
                    "format": "digital_pdf" if digital else "synthetic_scan_png",
                    "layout_family": truth.layout_family,
                    "table_style": truth.table_style,
                    "supplier_name": truth.vendor,
                    "split": "sealed",
                    "flags": truth.flags,
                    "ground_truth": {
                        "document_type": truth.document_type,
                        "vendor": truth.vendor,
                        "document_number": truth.document_number,
                        "invoice_number": truth.invoice_number,
                        "po_reference": truth.po_reference,
                        "document_date": truth.document_date,
                        "currency": truth.currency,
                        "subtotal": truth.subtotal,
                        "tax": truth.tax,
                        "total": truth.total,
                        "line_items": truth.line_items,
                    },
                }
            )
    manifest = {
        "schema_version": 3,
        "phase": "5c",
        "seed": 60317,
        "frozen_at": "2026-12-21T14:00:00Z",
        "total_documents": len(documents),
        "documents": documents,
    }
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps({"wrote": len(documents), "dir": str(SUITE_DIR)}, indent=2))


if __name__ == "__main__":
    main()