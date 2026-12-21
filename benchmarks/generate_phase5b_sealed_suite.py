"""Phase 5B sealed benchmark — 100+ docs, new layout families/suppliers (seed 51021)."""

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
SUITE_DIR = ROOT / "phase5b_sealed"
MANIFEST_PATH = SUITE_DIR / "manifest.json"

RNG = random.Random(51021)
LAYOUT_FAMILIES = 10
DOCS_PER_FAMILY = 11  # 110 documents

SUPPLIERS = [
    "Helios Materials GmbH",
    "Summit Rail Components",
    "Orion Packaging Systems",
    "BlueHarbor Medical Supply",
    "Keystone Forge & Tool",
    "Meridian Office Collective",
    "Prairie Agri Parts Ltd",
    "Cascade Robotics Inc",
    "Sterling Print House",
    "Vaultline Security Products",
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
    if doc_idx % 3 == 0:
        flags.append("rotated")
    if doc_idx % 4 == 0:
        flags.append("degraded_scan")
    if doc_idx % 5 == 1:
        flags.append("low_dpi")
    if doc_idx % 6 == 2:
        flags.append("skewed")
    if doc_idx % 7 == 0:
        flags.append("stamp_overlay")

    lines = []
    subtotal = 0.0
    for li in range(2 + (doc_idx % 3)):
        qty = 1 + ((family_idx + li) % 6)
        unit = round(6.25 + (family_idx * 0.47) + li * 0.15, 2)
        line_total = round(qty * unit, 2)
        subtotal += line_total
        sku = f"P5B-{family_idx:02d}-{li:02d}"
        desc = f"{supplier.split()[0]} catalog item {li + 1}"
        lines.append({"sku": sku, "description": desc, "qty": qty, "unit_price": unit, "line_total": line_total})

    tax = round(subtotal * 0.0825, 2)
    total = round(subtotal + tax, 2)
    # No intentional financial discrepancy in sealed set.

    inv = f"P5B-INV-{family_idx:04d}-{doc_idx:02d}"
    po = f"P5B-PO-{family_idx:04d}"
    grn = f"P5B-GRN-{family_idx:04d}-{doc_idx:02d}"
    number = inv if doc_type == "invoice" else (po if doc_type == "purchase_order" else grn)

    return GroundTruth(
        document_type=doc_type,
        vendor=supplier,
        document_number=number,
        invoice_number=inv if doc_type == "invoice" else None,
        po_reference=po if doc_type != "goods_receipt" else None,
        document_date=f"2026-{(family_idx % 10) + 3:02d}-{(doc_idx % 25) + 1:02d}",
        currency="USD",
        subtotal=_money(subtotal),
        tax=_money(tax),
        total=_money(total),
        line_items=lines,
        layout_family=layout,
        supplier_family=supplier.split()[0].lower(),
        split="sealed",
        flags=flags,
    )


def _render_body(truth: GroundTruth, layout: str) -> str:
    headers = {
        "invoice": ["Bill From:", f"  {truth.vendor}", f"Invoice No: {truth.invoice_number}", f"Sold To: Customer site {layout}"],
        "purchase_order": ["Supplier:", f"  {truth.vendor}", f"PO Number: {truth.document_number}"],
        "goods_receipt": ["Received From:", f"  {truth.vendor}", f"GRN: {truth.document_number}"],
    }
    lines = headers[truth.document_type] + [f"Date: {truth.document_date}", "", "Description / SKU / Qty / Unit / Amount"]
    for row in truth.line_items:
        lines.append(
            f"{row['description'][:30]} | {row['sku']} | {row['qty']} | ${row['unit_price']:.2f} | ${row['line_total']:.2f}"
        )
    lines.extend(["", f"Subtotal: ${truth.subtotal}", f"Tax: ${truth.tax}", f"Grand Total: ${truth.total} {truth.currency}"])
    return "\n".join(lines)


def _write_pdf(path: Path, body: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    c = canvas.Canvas(str(path), pagesize=letter)
    width, height = letter
    y = height - 54
    for line in body.splitlines():
        if y < 72:
            c.showPage()
            y = height - 54
        c.drawString(42, y, line[:100])
        y -= 12
    c.save()


def _write_scan_png(png_path: Path, truth: GroundTruth, body: str) -> None:
    img = Image.new("RGB", (1275, 1650), color=(248, 248, 245))
    draw = ImageDraw.Draw(img)
    font = ImageFont.load_default()
    y = 64
    for line in body.splitlines():
        draw.text((52, y), line[:96], fill=(20, 20, 20), font=font)
        y += 18
        if y > 1580:
            break
    if "rotated" in truth.flags:
        img = img.rotate(-1.2, expand=True, fillcolor=(248, 248, 245))
    if "degraded_scan" in truth.flags or "low_dpi" in truth.flags:
        img = ImageEnhance.Contrast(img).enhance(0.72)
        img = img.filter(ImageFilter.GaussianBlur(radius=0.8))
    if "skewed" in truth.flags:
        img = img.transform(img.size, Image.AFFINE, (1, 0.02, 0, 0, 1, 4))
    png_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(png_path, format="PNG", compress_level=6)


def main() -> None:
    documents: list[dict] = []
    for family in range(LAYOUT_FAMILIES):
        layout = f"sealed_family_{family:02d}"
        for doc_idx in range(DOCS_PER_FAMILY):
            truth = _build_truth(family, doc_idx, layout)
            digital = doc_idx % 2 == 0
            ext = "pdf" if digital else "png"
            rel = Path(layout) / f"{truth.document_type}_{family:02d}_{doc_idx:02d}.{ext}"
            out = SUITE_DIR / rel
            body = _render_body(truth, layout)
            if digital:
                _write_pdf(out, body)
            else:
                _write_scan_png(out, truth, body)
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
        "schema_version": 2,
        "phase": "5b",
        "seed": 51021,
        "frozen_at": "2026-12-21T12:00:00Z",
        "layout_families": LAYOUT_FAMILIES,
        "documents_per_family": DOCS_PER_FAMILY,
        "total_documents": len(documents),
        "split_policy": {
            "description": "Entire cohort sealed for independent Phase 5B evaluation only.",
            "splits": ["sealed"],
        },
        "documents": documents,
    }
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps({"wrote": len(documents), "path": str(SUITE_DIR)}, indent=2))


if __name__ == "__main__":
    main()