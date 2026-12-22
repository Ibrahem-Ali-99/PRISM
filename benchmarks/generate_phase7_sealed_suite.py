"""Phase 7 independent sealed cohort — seed 91234 (≥200 docs, unfamiliar D7 suppliers)."""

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
SUITE_DIR = ROOT / "phase7_sealed"
MANIFEST_PATH = SUITE_DIR / "manifest.json"

RNG = random.Random(91234)
LAYOUT_FAMILIES = 25
DOCS_PER_FAMILY = 8  # 200 documents

SUPPLIERS = [
    "D7 Apex Alloys GmbH",
    "D7 Boreal Circuitry",
    "D7 Crisp Med Devices",
    "D7 Delta Foundry Co",
    "D7 Ember Data Cables",
    "D7 Firma Plastics SA",
    "D7 Gulf Pump Systems",
    "D7 Helix Semiconductors",
    "D7 Ironclad Fasteners",
    "D7 Juno Lab Reagents",
    "D7 Kelvin Cooling Ltd",
    "D7 Lumen Optics Inc",
    "D7 Mosaic Ceramics",
    "D7 Northwind Bearings",
    "D7 Obsidian Tooling",
    "D7 Prairie Grain Milling",
    "D7 Quasar Displays",
    "D7 Ridgeline Hydraulics",
    "D7 Sterling Paper Mills",
    "D7 Timberframe Lumber",
    "D7 Ultraviolet Coatings",
    "D7 Vantage Robotics",
    "D7 Whitewater Filtration",
    "D7 Xenon Battery Labs",
    "D7 Yardarm Marine Supply",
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
    table_style = ["pipe", "classic", "grid"][doc_idx % 3]
    flags: list[str] = []
    if doc_idx % 3 == 0:
        flags.append("degraded_scan")
    if doc_idx % 4 == 1:
        flags.append("skewed")
    if doc_idx % 5 == 2:
        flags.append("low_dpi")
    if doc_idx % 7 == 3:
        flags.append("financial_discrepancy_advisory")
    if doc_idx % 6 == 4:
        flags.append("multi_page_table")
    lines = []
    subtotal = 0.0
    n_lines = 3 + (doc_idx % 4) if table_style == "grid" else 2 + (doc_idx % 2)
    for li in range(n_lines):
        qty = 2 + ((family + li) % 6)
        unit = round(8.5 + family * 0.29 + li * 0.23, 2)
        lt = round(qty * unit, 2)
        subtotal += lt
        sku = f"D7-{family:02d}-{li:02d}"
        desc = f"{vendor.split()[1]} spec part {li + 1} — qualifier string {family}-{doc_idx}"
        lines.append({"sku": sku, "description": desc, "qty": qty, "unit_price": unit, "line_total": lt})
    tax = round(subtotal * 0.0825, 2)
    total = round(subtotal + tax, 2)
    if "financial_discrepancy_advisory" in flags and doc_type == "invoice":
        total = round(total + 0.07, 2)  # intentional advisory mismatch in GT metadata only for recon tests
    inv = f"D7-INV-{family:04d}-{doc_idx:02d}"
    po = f"D7-PO-{family:04d}"
    grn = f"D7-GRN-{family:04d}-{doc_idx:02d}"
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
        layout_family=f"d7_family_{family:02d}",
        table_style=table_style,
        split="sealed",
        flags=flags,
    )


def _render(truth: GroundTruth) -> str:
    title = {"invoice": "COMMERCIAL INVOICE", "purchase_order": "PURCHASE ORDER", "goods_receipt": "RECEIVING REPORT"}[
        truth.document_type
    ]
    head = [title, f"Supplier: {truth.vendor}", f"Issue Date: {truth.document_date}", f"Currency: {truth.currency}"]
    if truth.invoice_number:
        head.append(f"Invoice Number: {truth.invoice_number}")
    if truth.document_type == "purchase_order":
        head.append(f"PO No.: {truth.document_number}")
    if truth.po_reference and truth.document_type == "invoice":
        head.append(f"Customer PO: {truth.po_reference}")
    if truth.document_type == "goods_receipt":
        head.append(f"GRN: {truth.document_number}")
    body = head + [""]
    if truth.table_style == "pipe":
        body.append("Description | SKU | Qty | Unit Price | Line Total")
        for row in truth.line_items:
            body.append(
                f"{row['description'][:40]} | {row['sku']} | {row['qty']} | ${row['unit_price']:.2f} | ${row['line_total']:.2f}"
            )
    elif truth.table_style == "grid":
        body.append("SKU\tQty\tUnit\tAmount\tDescription")
        for row in truth.line_items:
            body.append(f"{row['sku']}\t{row['qty']}\t${row['unit_price']:.2f}\t${row['line_total']:.2f}\t{row['description'][:50]}")
    else:
        body.append("Items:")
        for i, row in enumerate(truth.line_items, 1):
            body.append(
                f"({i}) {row['sku']} qty={row['qty']} @ ${row['unit_price']:.2f} → ${row['line_total']:.2f}"
            )
    body.extend(["", f"Subtotal USD {truth.subtotal}", f"Sales Tax {truth.tax}", f"Amount Due {truth.total}"])
    if "multi_page_table" in truth.flags:
        body.extend(["", "Continued on next page…", "—" * 40])
        for row in truth.line_items:
            body.append(f"Continued: {row['sku']} {row['qty']} @ {row['unit_price']}")
    return "\n".join(body)


def _write_pdf(path: Path, body: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    c = canvas.Canvas(str(path), pagesize=letter)
    y = letter[1] - 54
    for line in body.splitlines():
        if y < 72:
            c.showPage()
            y = letter[1] - 54
        c.drawString(42, y, line[:110])
        y -= 12
    c.save()


def _write_png(path: Path, truth: GroundTruth, body: str) -> None:
    img = Image.new("RGB", (1400, 1800), (248, 248, 245))
    draw = ImageDraw.Draw(img)
    font = ImageFont.load_default()
    y = 56
    for line in body.splitlines():
        draw.text((40, y), line[:100], fill=(12, 12, 12), font=font)
        y += 17
    if "degraded_scan" in truth.flags:
        img = ImageEnhance.Contrast(img).enhance(0.65)
        img = img.filter(ImageFilter.GaussianBlur(radius=1.1))
    if "low_dpi" in truth.flags:
        img = img.resize((int(img.width * 0.72), int(img.height * 0.72)), Image.BILINEAR)
        img = img.resize((1400, 1800), Image.BILINEAR)
    if "skewed" in truth.flags:
        img = img.transform(img.size, Image.AFFINE, (1, 0.02, 0, 0, 1, 10))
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
        "schema_version": 4,
        "phase": "7_sealed",
        "seed": 91234,
        "frozen_at": None,
        "total_documents": len(documents),
        "documents": documents,
    }
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps({"wrote": len(documents), "dir": str(SUITE_DIR)}, indent=2))


if __name__ == "__main__":
    main()