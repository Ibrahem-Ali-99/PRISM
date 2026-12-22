"""Phase 8 final independent cohort — unseen P8 suppliers/layouts (seed 47821, ≥200 invoices)."""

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
SUITE_DIR = ROOT / "phase8_independent"
MANIFEST_PATH = SUITE_DIR / "manifest.json"
PROCUREMENT_PATH = SUITE_DIR / "procurement_fixtures.json"

RNG = random.Random(47821)
LAYOUT_FAMILIES = 40
INVOICES_PER_FAMILY = 5  # 200 invoices

SUPPLIERS = [
    "P8 Sterling Wire Co",
    "P8 Harbor Valve LLC",
    "P8 Mesa Chemical Supply",
    "P8 Ridgeline Fasteners",
    "P8 Cobalt Sensor Works",
    "P8 Prairie Grain Milling",
    "P8 Summit Pallet Group",
    "P8 Nova Electric Motors",
    "P8 Cedar Packaging Ltd",
    "P8 Orion Hydraulics",
    "P8 Flint Refractory GmbH",
    "P8 Lattice PCB Fabricators",
    "P8 Copperfield Tubing",
    "P8 Granite Industrial Coatings",
    "P8 Larkspur Logistics",
    "P8 Tidal Pump Technologies",
    "P8 Amber Adhesives SA",
    "P8 Vertex Safety Gear",
    "P8 Willow Textile Imports",
    "P8 Zephyr Cooling Systems",
    "P8 Irongate Foundry",
    "P8 Marble Automation Inc",
    "P8 Nimbus Cloud Racks",
    "P8 Opal Instrumentation",
    "P8 Quartz Bearing Co",
    "P8 Redwood Lumber Partners",
    "P8 Sapphire Lens Labs",
    "P8 Thunderbolt Cables",
    "P8 Upland Ceramics",
    "P8 Vivid Dye Works",
    "P8 Whitestone Aggregates",
    "P8 Xenon Lighting EU",
    "P8 Yarn Works International",
    "P8 Zinc Galvanizing PLC",
    "P8 Atlas Forge Tools",
    "P8 Bridgewater Filters",
    "P8 Cascade Hose & Fitting",
    "P8 Driftwood Marine Parts",
    "P8 Ember Steel Treating",
    "P8 Falcon Robotics Parts",
]

INV_STYLES = [
    lambda fam, idx: f"BILL-P8-{fam:04d}-{idx:02d}",
    lambda fam, idx: f"FAC-2027/{fam:03d}{idx:02d}",
    lambda fam, idx: f"INV/P8/{fam:02d}-{idx:02d}",
    lambda fam, idx: f"2027.{fam:04d}.{idx:03d}",
    lambda fam, idx: f"P8-INV-{fam:02d}{idx:02d}X",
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
        qty = 1 + ((family + li + doc_idx) % 8)
        unit = round(6.25 + family * 0.17 + li * 0.31, 2)
        lt = round(qty * unit, 2)
        subtotal += lt
        sku = f"P8-{family:02d}-{li:01d}"
        desc = f"{vendor.split()[1]} grade-{li} assembly {family}-{doc_idx}"
        lines.append({"sku": sku, "description": desc, "qty": qty, "unit_price": unit, "line_total": lt})

    tax = round(subtotal * 0.0825, 2)
    total = round(subtotal + tax, 2)
    if "financial_discrepancy" in flags:
        total = round(total + 0.09, 2)

    inv_no = INV_STYLES[family % len(INV_STYLES)](family, doc_idx)
    po = None if "missing_po_reference" in flags else f"P8-PO-{family:04d}-{doc_idx:02d}"

    return GroundTruth(
        document_type="invoice",
        vendor=vendor,
        document_number=inv_no,
        invoice_number=inv_no,
        po_reference=po,
        document_date=f"2027-{(family % 11) + 1:02d}-{(doc_idx % 25) + 3:02d}",
        currency="USD",
        subtotal=_money(subtotal),
        tax=_money(tax),
        total=_money(total),
        line_items=lines,
        layout_family=f"p8_layout_{family:02d}",
        table_style=table_style,
        split="final_independent",
        flags=flags,
    )


def _render(truth: GroundTruth) -> str:
    header = [
        "TAX INVOICE",
        f"Vendor: {truth.vendor}",
        f"Date: {truth.document_date}",
    ]
    if truth.table_style == "tabs":
        header.append(f"Invoice No.\t{truth.invoice_number}")
    else:
        header.append(f"Invoice #: {truth.invoice_number}")
    if truth.po_reference:
        header.append(f"PO Reference: {truth.po_reference}")
    header.append("")

    if truth.table_style == "classic":
        header.append("Line items:")
        for i, row in enumerate(truth.line_items, 1):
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
        footer = [
            "",
            f"Subtotal ${truth.subtotal}",
            f"Tax: ${truth.tax}",
            f"Total Due {truth.total} {truth.currency}",
        ]
    else:
        footer = [
            "",
            f"Subtotal: ${truth.subtotal}",
            f"Tax (8.25%): ${truth.tax}",
            f"Total Due: ${truth.total} {truth.currency}",
        ]
    return "\n".join(header + footer)


def _write_pdf(path: Path, body: str, *, digital: bool) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    c = canvas.Canvas(str(path), pagesize=letter)
    width, height = letter
    y = height - 54
    for line in body.splitlines():
        if y < 72:
            c.showPage()
            y = height - 54
        c.drawString(54 if digital else 50, y, line[:96])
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
        img = img.rotate(1.2, expand=True, fillcolor="white")
    if "degraded_scan" in truth.flags:
        img = ImageEnhance.Contrast(img).enhance(0.72)
        img = img.filter(ImageFilter.GaussianBlur(radius=0.55))
    png_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(png_path, format="PNG")


def _catalog_ids(vendor: str, sku: str) -> tuple[str, str]:
    sid = f"sup_p8_{hashlib.sha256(vendor.encode()).hexdigest()[:8]}"
    pid = f"prd_p8_{hashlib.sha256(sku.encode()).hexdigest()[:10]}"
    return sid, pid


def _procurement_fixture(truth: GroundTruth) -> dict | None:
    if not truth.po_reference or truth.document_type != "invoice":
        return None
    sid, _ = _catalog_ids(truth.vendor, truth.line_items[0]["sku"])
    pols = []
    grls = []
    for seq, row in enumerate(truth.line_items):
        _, pid = _catalog_ids(truth.vendor, row["sku"])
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
        layout = f"p8_layout_{family:02d}"
        for doc_idx in range(INVOICES_PER_FAMILY):
            truth = _build_invoice(family, doc_idx)
            digital = doc_idx % 2 == 0
            ext = "pdf" if digital else "png"
            rel = Path("final_independent") / layout / f"invoice_{family:02d}_{doc_idx:02d}.{ext}"
            out = SUITE_DIR / rel
            body = _render(truth)
            if digital:
                _write_pdf(out, body, digital=True)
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
        "phase": "8_final_independent",
        "seed": 47821,
        "layout_families": LAYOUT_FAMILIES,
        "invoices_per_family": INVOICES_PER_FAMILY,
        "total_documents": len(documents),
        "split_policy": {"final_independent": "never used in prior tuning or Phase 7 eval"},
        "documents": documents,
    }
    SUITE_DIR.mkdir(parents=True, exist_ok=True)
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    PROCUREMENT_PATH.write_text(json.dumps({"by_po_reference": procurement}, indent=2), encoding="utf-8")
    print(f"Wrote {len(documents)} invoices to {SUITE_DIR}")


if __name__ == "__main__":
    main()