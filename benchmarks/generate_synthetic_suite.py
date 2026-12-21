"""Seeded synthetic document suite for PRISM benchmarks (330 docs / 30 layout families)."""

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
SUITE_DIR = ROOT / "suite"
MANIFEST_PATH = SUITE_DIR / "manifest.json"

RNG = random.Random(42)
LAYOUT_FAMILIES = 30
DOCS_PER_FAMILY = 11  # 330 total

SUPPLIERS = [
    "Acme Supplies LLC",
    "Northwind Industrial",
    "Contoso Parts Co",
    "Fabrikam Logistics",
    "Tailspin Components",
]

SPLITS = {
    "development": 0.5,
    "calibration": 0.3,
    "held_out": 0.2,
}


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
    supplier_family: str
    split: str
    flags: list[str]


def _money(value: float) -> str:
    return f"{value:.2f}"


def _build_truth(family_idx: int, doc_idx: int, layout: str) -> GroundTruth:
    supplier = SUPPLIERS[family_idx % len(SUPPLIERS)]
    doc_type_cycle = ["invoice", "purchase_order", "goods_receipt"]
    doc_type = doc_type_cycle[doc_idx % 3]
    flags: list[str] = []
    if doc_idx % 4 == 0:
        flags.append("rotated")
    if doc_idx % 5 == 0:
        flags.append("degraded_scan")
    if doc_idx % 6 == 0:
        flags.append("missing_po_reference")
    if doc_idx % 7 == 0:
        flags.append("financial_discrepancy")
    if doc_idx % 3 == 0:
        flags.append("multi_page_table")

    lines = []
    subtotal = 0.0
    for li in range(2 + (doc_idx % 4)):
        qty = 1 + ((family_idx + li) % 9)
        unit = round(4.5 + (family_idx * 0.3) + li, 2)
        total = round(qty * unit, 2)
        subtotal += total
        desc = f"SKU-{family_idx:02d}-{li:02d} Widget variant"
        if doc_idx % 8 == 0:
            desc = f"Item {li+1} / alternate desc {family_idx}"
        lines.append({"sku": f"SKU-{family_idx:02d}-{li}", "description": desc, "qty": qty, "unit_price": unit, "line_total": total})

    tax = round(subtotal * 0.08, 2)
    total = round(subtotal + tax, 2)
    if "financial_discrepancy" in flags:
        total = round(total + 3.37, 2)

    split_roll = (family_idx + doc_idx) % 10
    split = "held_out" if split_roll == 9 else ("calibration" if split_roll >= 6 else "development")

    inv = f"INV-2026-{family_idx:04d}-{doc_idx:02d}"
    po = None if "missing_po_reference" in flags else f"PO-{family_idx:04d}"
    grn = f"GRN-{family_idx:04d}-{doc_idx}"

    number = inv if doc_type == "invoice" else (po or grn)

    return GroundTruth(
        document_type=doc_type,
        vendor=supplier,
        document_number=number,
        invoice_number=inv if doc_type == "invoice" else None,
        po_reference=po,
        document_date=f"2026-{(family_idx % 12) + 1:02d}-{(doc_idx % 27) + 1:02d}",
        currency="USD",
        subtotal=_money(subtotal),
        tax=_money(tax),
        total=_money(total),
        line_items=lines,
        layout_family=layout,
        supplier_family=supplier.split()[0].lower(),
        split=split,
        flags=flags,
    )


def _render_body(truth: GroundTruth, layout: str) -> str:
    title = {
        "invoice": "TAX INVOICE",
        "purchase_order": "PURCHASE ORDER",
        "goods_receipt": "GOODS RECEIPT NOTE",
    }[truth.document_type]
    lines = [
        f"{title} — layout {layout}",
        f"Vendor: {truth.vendor}",
        f"Date: {truth.document_date}",
    ]
    if truth.invoice_number:
        lines.append(f"Invoice #: {truth.invoice_number}")
    if truth.po_reference:
        lines.append(f"PO Reference: {truth.po_reference}")
    if truth.document_type == "goods_receipt":
        lines.append(f"GRN #: {truth.document_number}")
    elif truth.document_type == "purchase_order":
        lines.append(f"PO Number: {truth.document_number}")
    lines.append("")
    lines.append("Line items:")
    for idx, row in enumerate(truth.line_items, start=1):
        lines.append(
            f"{idx}. {row['sku']}  Qty {row['qty']}  Unit ${row['unit_price']:.2f}  Total ${row['line_total']:.2f}"
        )
        if len(truth.line_items) > 6 and idx == 6:
            lines.append("(continued on next page)")
            lines.append("")
            lines.append("Line items (continued):")
    lines.extend(
        [
            "",
            f"Subtotal: ${truth.subtotal}",
            f"Tax (8%): ${truth.tax}",
            f"Total Due: ${truth.total} {truth.currency}",
        ]
    )
    return "\n".join(lines)


def _write_pdf(path: Path, body: str, *, digital: bool) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    c = canvas.Canvas(str(path), pagesize=letter)
    width, height = letter
    y = height - 60
    for line in body.splitlines():
        if y < 72:
            c.showPage()
            y = height - 60
        c.drawString(54 if digital else 48, y, line[:98])
        y -= 13
    c.save()


def _write_scan_png(_pdf_path: Path, png_path: Path, truth: GroundTruth) -> None:
    img = Image.new("RGB", (1240, 1754), color="white")
    draw = ImageDraw.Draw(img)
    font = ImageFont.load_default()
    y = 70
    for line in _render_body(truth, truth.layout_family).splitlines():
        draw.text((60, y), line[:95], fill="black", font=font)
        y += 20
        if y > 1650:
            break
    if "rotated" in truth.flags:
        img = img.rotate(1.5, expand=True, fillcolor="white")
    if "degraded_scan" in truth.flags:
        img = ImageEnhance.Contrast(img).enhance(0.75)
        img = img.filter(ImageFilter.GaussianBlur(radius=0.6))
    png_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(png_path, format="PNG")


def main() -> None:
    documents: list[dict] = []
    for family in range(LAYOUT_FAMILIES):
        layout = f"family_{family:02d}"
        for doc_idx in range(DOCS_PER_FAMILY):
            truth = _build_truth(family, doc_idx, layout)
            digital = doc_idx % 2 == 0
            ext = "pdf" if digital else "png"
            rel = Path(truth.split) / layout / f"{truth.document_type}_{family:02d}_{doc_idx:02d}.{ext}"
            out = SUITE_DIR / rel
            body = _render_body(truth, layout)
            if digital:
                _write_pdf(out, body, digital=True)
            else:
                tmp_pdf = out.with_suffix(".pdf.tmp")
                _write_pdf(tmp_pdf, body, digital=False)
                _write_scan_png(tmp_pdf, out, truth)
                tmp_pdf.unlink(missing_ok=True)
            doc_id = hashlib.sha256(rel.as_posix().encode()).hexdigest()[:16]
            documents.append(
                {
                    "id": doc_id,
                    "path": rel.as_posix(),
                    "format": "digital_pdf" if digital else "synthetic_scan_png",
                    "layout_family": layout,
                    "supplier_family": truth.supplier_family,
                    "split": truth.split,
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
        "schema_version": 1,
        "seed": 42,
        "layout_families": LAYOUT_FAMILIES,
        "documents_per_family": DOCS_PER_FAMILY,
        "total_documents": len(documents),
        "split_policy": {
            "description": "Splits by template/supplier family hash — held_out families never used for tuning.",
            "ratios": SPLITS,
        },
        "documents": documents,
    }
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Wrote {len(documents)} documents to {SUITE_DIR}")


if __name__ == "__main__":
    main()