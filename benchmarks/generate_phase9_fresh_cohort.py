"""Phase 9 fresh holdout — unseen P9 suppliers/layouts (seed 59137). Not used in optimization."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

ROOT = Path(__file__).resolve().parent
SUITE_DIR = ROOT / "phase9_fresh"
MANIFEST_PATH = SUITE_DIR / "manifest.json"
PROCUREMENT_PATH = SUITE_DIR / "procurement_fixtures.json"

LAYOUT_FAMILIES = 35
INVOICES_PER_FAMILY = 6

SUPPLIERS = [
    f"P9 {name} Industrial"
    for name in [
        "Axiom",
        "Briar",
        "Cinder",
        "Dusk",
        "Ember",
        "Fjord",
        "Grove",
        "Haven",
        "Iris",
        "Juniper",
        "Kestrel",
        "Lumen",
        "Mason",
        "Nimbus",
        "Oriel",
        "Pillar",
        "Quartz",
        "Raven",
        "Solace",
        "Tundra",
        "Umber",
        "Violet",
        "Weld",
        "Xenon",
        "Yield",
        "Zephyr",
        "Anchor",
        "Brook",
        "Canyon",
        "Delta",
        "Echo",
        "Frost",
        "Glade",
        "Harbor",
        "Iron",
    ]
]

INV_STYLES = [
    lambda fam, idx: f"INV-2028-{fam:04d}-{idx:02d}",
    lambda fam, idx: f"2028.{fam:04d}.{idx:03d}",
    lambda fam, idx: f"INV-2028-{fam:02d}X{idx:02d}",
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


def _build_invoice(family: int, doc_idx: int) -> GroundTruth:
    vendor = SUPPLIERS[family % len(SUPPLIERS)]
    table_style = ["classic", "tabs", "compact"][doc_idx % 3]
    flags: list[str] = []
    if doc_idx % 4 == 0:
        flags.append("degraded_scan")
    if doc_idx % 5 == 1:
        flags.append("skewed")
    if doc_idx % 7 == 2:
        flags.append("financial_discrepancy")
    if doc_idx % 11 == 3:
        flags.append("missing_po_reference")

    lines = []
    subtotal = 0.0
    n_lines = 2 + (doc_idx % 3)
    for li in range(n_lines):
        qty = 1 + ((family + li + doc_idx) % 7)
        unit = round(5.9 + family * 0.19 + li * 0.27, 2)
        lt = round(qty * unit, 2)
        subtotal += lt
        sku = f"SKU-{family:02d}-{li}"
        lines.append(
            {
                "sku": sku,
                "description": f"{vendor} assembly {li}",
                "qty": qty,
                "unit_price": unit,
                "line_total": lt,
            }
        )

    tax = round(subtotal * 0.0825, 2)
    total = round(subtotal + tax, 2)
    if "financial_discrepancy" in flags:
        total = round(total + 0.11, 2)

    inv_no = INV_STYLES[doc_idx % len(INV_STYLES)](family, doc_idx)
    po = None if "missing_po_reference" in flags else f"PO-9{family:04d}-{doc_idx:02d}"

    return GroundTruth(
        document_type="invoice",
        vendor=vendor,
        document_number=inv_no,
        invoice_number=inv_no,
        po_reference=po,
        document_date=f"2028-{(family % 10) + 3:02d}-{(doc_idx % 23) + 4:02d}",
        currency="USD",
        subtotal=_money(subtotal),
        tax=_money(tax),
        total=_money(total),
        line_items=lines,
        layout_family=f"p9_layout_{family:02d}",
        table_style=table_style,
        split="fresh_holdout",
        flags=flags,
    )


def _render(truth: GroundTruth) -> str:
    header = ["TAX INVOICE", f"Vendor: {truth.vendor}", f"Date: {truth.document_date}"]
    if truth.table_style == "tabs":
        header.append(f"Invoice No.\t{truth.invoice_number}")
    else:
        header.append(f"Invoice #: {truth.invoice_number}")
    if truth.po_reference:
        header.append(f"PO Reference: {truth.po_reference}")
    header.append("")

    if truth.table_style == "classic":
        header.append("Line items:")
        for i, row in enumerate(truth.line_items, start=1):
            header.append(
                f"{i}. {row['sku']}  Qty {row['qty']}  Unit ${row['unit_price']:.2f}  Total ${row['line_total']:.2f}"
            )
    elif truth.table_style == "tabs":
        header.append("SKU\tQty\tUnit\tAmount")
        for row in truth.line_items:
            header.append(f"{row['sku']}\t{row['qty']}\t{row['unit_price']:.2f}\t{row['line_total']:.2f}")
    else:
        for row in truth.line_items:
            header.append(
                f"{row['sku']} x{row['qty']} @ ${row['unit_price']:.2f} = ${row['line_total']:.2f}"
            )

    if truth.table_style == "compact":
        footer = ["", f"Subtotal ${truth.subtotal}", f"Tax: ${truth.tax}", f"Total Due {truth.total} {truth.currency}"]
    else:
        footer = [
            "",
            f"Subtotal: ${truth.subtotal}",
            f"Tax (8.25%): ${truth.tax}",
            f"Total Due: ${truth.total} {truth.currency}",
        ]
    return "\n".join(header + footer)


def _write_pdf(path: Path, body: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    c = canvas.Canvas(str(path), pagesize=letter)
    _, height = letter
    y = height - 54
    for line in body.splitlines():
        if y < 72:
            c.showPage()
            y = height - 54
        c.drawString(54, y, line[:96])
        y -= 13
    c.save()


def _write_scan_png(png_path: Path, truth: GroundTruth) -> None:
    img = Image.new("RGB", (1240, 1754), color="white")
    draw = ImageDraw.Draw(img)
    font = ImageFont.load_default()
    y = 64
    for line in _render(truth).splitlines():
        draw.text((56, y), line[:94], fill="black", font=font)
        y += 19
        if y > 1680:
            break
    if "skewed" in truth.flags:
        img = img.rotate(1.1, expand=True, fillcolor="white")
    if "degraded_scan" in truth.flags:
        img = ImageEnhance.Contrast(img).enhance(0.71)
        img = img.filter(ImageFilter.GaussianBlur(radius=0.5))
    png_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(png_path, format="PNG")


def _procurement_fixture(truth: GroundTruth) -> dict | None:
    if not truth.po_reference:
        return None
    sid = f"sup_p9_{hashlib.sha256(truth.vendor.encode()).hexdigest()[:8]}"
    pols, grls = [], []
    for seq, row in enumerate(truth.line_items):
        pid = f"prd_p9_{hashlib.sha256(row['sku'].encode()).hexdigest()[:10]}"
        pol_id = f"pol_{truth.po_reference}_{seq}"
        pols.append(
            {
                "id": pol_id,
                "product_id": pid,
                "ordered_qty": str(row["qty"]),
                "received_qty": str(row["qty"]),
                "previously_invoiced_qty": "0",
                "unit_price": str(row["unit_price"]),
                "uom_code": "ea",
            }
        )
        grls.append(
            {
                "id": f"grl_{truth.po_reference}_{seq}",
                "product_id": pid,
                "po_line_id": pol_id,
                "received_qty": str(row["qty"]),
            }
        )
    return {
        "po_reference": truth.po_reference,
        "supplier_catalog_id": sid,
        "purchase_order": {
            "id": f"po_{truth.po_reference}",
            "supplier_id": sid,
            "name": truth.po_reference,
            "currency": truth.currency,
            "lines": pols,
        },
        "goods_receipts": [
            {
                "id": f"gr_{truth.po_reference}",
                "supplier_id": sid,
                "po_id": f"po_{truth.po_reference}",
                "lines": grls,
            }
        ],
        "gt_invoice_financially_valid": "financial_discrepancy" not in truth.flags,
    }


def main() -> None:
    documents: list[dict] = []
    procurement: dict[str, dict] = {}
    for family in range(LAYOUT_FAMILIES):
        layout = f"p9_layout_{family:02d}"
        for doc_idx in range(INVOICES_PER_FAMILY):
            truth = _build_invoice(family, doc_idx)
            digital = doc_idx % 2 == 0
            ext = "pdf" if digital else "png"
            rel = Path("fresh_holdout") / layout / f"invoice_{family:02d}_{doc_idx:02d}.{ext}"
            out = SUITE_DIR / rel
            body = _render(truth)
            if digital:
                _write_pdf(out, body)
            else:
                _write_scan_png(out, truth)

            if truth.po_reference:
                fix = _procurement_fixture(truth)
                if fix:
                    procurement[truth.po_reference] = fix

            doc_id = hashlib.sha256(rel.as_posix().encode()).hexdigest()[:16]
            documents.append(
                {
                    "id": doc_id,
                    "path": rel.as_posix(),
                    "format": "digital_pdf" if digital else "synthetic_scan_png",
                    "layout_family": layout,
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
        "phase": "9_fresh_holdout",
        "seed": 59137,
        "layout_families": LAYOUT_FAMILIES,
        "invoices_per_family": INVOICES_PER_FAMILY,
        "total_documents": len(documents),
        "split_policy": {"fresh_holdout": "Not used in Phase 8 optimization or earlier tuning"},
        "documents": documents,
    }
    SUITE_DIR.mkdir(parents=True, exist_ok=True)
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    PROCUREMENT_PATH.write_text(json.dumps({"by_po_reference": procurement}, indent=2), encoding="utf-8")
    print(f"Wrote {len(documents)} invoices to {SUITE_DIR}")


if __name__ == "__main__":
    main()