"""Phase 9 diverse holdout: layouts, identifiers and tables not present in any earlier cohort.

Authored after the implementation freeze and evaluated once. Do not tune extraction from it.
Procurement records describe what was ordered and received; invalid invoices deviate from them.
"""

from __future__ import annotations

import hashlib
import json
import random
from pathlib import Path

import pdfplumber
from PIL import ImageEnhance, ImageFilter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from reportlab.platypus import Table, TableStyle

ROOT = Path(__file__).resolve().parent
SUITE_DIR = ROOT / "phase9_diverse"
SEED = 71903
TENANT = "tenant_benchmark"
FAMILIES = 24
PER_FAMILY = 9  # 216 invoices

SUPPLIERS = [
    "Halvorsen Marine Supply AS", "Okafor Precision Castings", "Delacroix Pneumatics SARL",
    "Tanaka Bearing Works", "Brightwell Coatings Ltd", "Meridian Cable and Wire", "Kovac Tooling d.o.o.",
    "Pemberton Gasket Company", "Sundaram Process Equipment", "Lindqvist Filtration AB",
    "Arroyo Electrical Distributors", "Castellan Fastening Systems", "Nordahl Hydraulik",
    "Whitcombe Abrasives", "Ferraro Valve Industries", "Achterberg Packaging BV", "Mbeki Safety Products",
    "Volkov Instrument Plant", "Greenslade Lubricants", "Ibanez Refrigeration Parts",
    "Fitzgerald Compressor Services", "Yamamoto Sensor Devices", "Oyelaran Steel Stockists",
    "Rasmussen Conveyor Parts",
]
ITEMS = [
    "Deep groove ball bearing", "Hex flange bolt M10", "Nitrile O-ring kit", "Pressure transmitter",
    "Hydraulic return filter", "Solenoid valve 24V", "Braided hose assembly", "Cutting disc 125mm",
    "Terminal block 4mm", "Gear pump seal set", "Proximity switch", "Cable gland PG16",
]
SKU_STYLES = [
    lambda n: f"HX-{20000 + n}", lambda n: f"BRG.{6200 + n}.ZZ", lambda n: f"{4410000 + n}",
    lambda n: f"VLV/{n:03d}/A", lambda n: f"KT{n:05d}", lambda n: f"M-{n:03d}-SS",
]
INVOICE_NO_STYLES = [
    lambda f, i: f"SI-{480000 + f * 100 + i}", lambda f, i: f"{90020000 + f * 100 + i}",
    lambda f, i: f"RE2029-{f:02d}{i:02d}", lambda f, i: f"ARV/29/{f:02d}/{i:03d}",
    lambda f, i: f"CI{f:02d}-{7000 + i}", lambda f, i: f"IN{29000 + f * 10 + i}",
]
LABELS = [
    {"title": "INVOICE", "no": "Invoice Number", "date": "Invoice Date", "po": "PO Number",
     "sub": "Subtotal", "tax": "Tax", "total": "Total Due"},
    {"title": "TAX INVOICE", "no": "Invoice No", "date": "Date", "po": "Purchase Order",
     "sub": "Net Amount", "tax": "VAT", "total": "Amount Due"},
    {"title": "COMMERCIAL INVOICE", "no": "Document No", "date": "Issue Date", "po": "Your Order",
     "sub": "Sub-total", "tax": "Sales Tax", "total": "Balance Due"},
    {"title": "INVOICE", "no": "Invoice #", "date": "Dated", "po": "Order Ref",
     "sub": "Total before tax", "tax": "GST", "total": "Grand Total"},
]
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
TABLES = ["ruled_grid", "columns_description_first", "columns_code_first", "zebra_line_numbered"]
# Invalid transaction types; None means a valid invoice.
DEFECTS = [None, None, None, None, None, None, "total_overstated", "quantity_not_received", "unit_price_above_po"]


def _money(value: float) -> str:
    return f"{value:.2f}"


def _build(rng: random.Random, family: int, idx: int, catalog: list[dict]) -> dict:
    ordered = []
    for item in rng.sample(catalog, rng.randint(2, 5)):
        ordered.append({**item, "qty": rng.randint(1, 40), "unit_price": round(rng.uniform(2.5, 480.0), 2)})
    defect = DEFECTS[(idx + family) % len(DEFECTS)]
    billed = [dict(row) for row in ordered]
    if defect == "quantity_not_received":
        billed[0]["qty"] += rng.randint(2, 6)
    elif defect == "unit_price_above_po":
        billed[0]["unit_price"] = round(billed[0]["unit_price"] * 1.12, 2)
    for row in billed:
        row["line_total"] = round(row["qty"] * row["unit_price"], 2)
    subtotal = round(sum(r["line_total"] for r in billed), 2)
    rate = [0.05, 0.0825, 0.19, 0.20][family % 4]
    tax = round(subtotal * rate, 2)
    total = round(subtotal + tax, 2)
    if defect == "total_overstated":
        total = round(total + rng.uniform(5.0, 90.0), 2)
    year, month, day = 2029, rng.randint(1, 12), rng.randint(1, 28)
    return {
        "ordered": ordered, "billed": billed, "defect": defect,
        "invoice_number": INVOICE_NO_STYLES[family % len(INVOICE_NO_STYLES)](family, idx),
        "po": f"45{family:02d}{idx:02d}{rng.randint(100, 999)}",
        "iso_date": f"{year}-{month:02d}-{day:02d}",
        "shown_date": [f"{year}-{month:02d}-{day:02d}", f"{day} {MONTHS[month - 1]} {year}"][family % 2],
        "subtotal": subtotal, "tax": tax, "total": total,
    }


def _draw(path: Path, vendor: str, doc: dict, family: int) -> None:
    labels = LABELS[family % len(LABELS)]
    table_kind = TABLES[(family // 4 + family) % len(TABLES)]
    width, height = A4
    c = canvas.Canvas(str(path), pagesize=A4, invariant=1)
    split_header = family % 3 == 0
    c.setFont("Helvetica-Bold", 15)
    c.drawString(48, height - 56, vendor)
    c.setFont("Helvetica-Bold", 12)
    c.drawRightString(width - 48, height - 56, labels["title"])
    c.setFont("Helvetica", 10)
    meta = [(labels["no"], doc["invoice_number"]), (labels["date"], doc["shown_date"]), (labels["po"], doc["po"])]
    y = height - 86
    for label, value in meta:
        if split_header:
            c.drawString(340, y, label)
            c.drawRightString(width - 48, y, value)
        else:
            c.drawString(48, y, f"{label}: {value}")
        y -= 15
    y -= 20

    if table_kind == "columns_code_first":
        head = ["Item Code", "Qty", "Unit Price", "Amount"]
        rows = [[r["sku"], str(r["qty"]), _money(r["unit_price"]), _money(r["line_total"])] for r in doc["billed"]]
        widths = [190, 60, 100, 110]
    elif table_kind == "zebra_line_numbered":
        head = ["#", "Part No.", "Description", "Quantity", "Price", "Line Total"]
        rows = [[str(n), r["sku"], r["name"], str(r["qty"]), _money(r["unit_price"]), _money(r["line_total"])]
                for n, r in enumerate(doc["billed"], 1)]
        widths = [22, 90, 170, 55, 65, 75]
    else:
        head = ["Description", "Code", "Qty", "Unit Price", "Amount"]
        rows = [[r["name"], r["sku"], str(r["qty"]), _money(r["unit_price"]), _money(r["line_total"])]
                for r in doc["billed"]]
        widths = [180, 100, 45, 75, 80]
    style = [("FONT", (0, 0), (-1, -1), "Helvetica", 9), ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 9),
             ("ALIGN", (-3, 0), (-1, -1), "RIGHT")]
    if table_kind == "ruled_grid":
        style.append(("GRID", (0, 0), (-1, -1), 0.6, colors.black))
    elif table_kind == "zebra_line_numbered":
        style.append(("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.whitesmoke, colors.white]))
    table = Table([head, *rows], colWidths=widths)
    table.setStyle(TableStyle(style))
    _, table_height = table.wrapOn(c, width - 96, height)
    table.drawOn(c, 48, y - table_height)
    y -= table_height + 28

    c.setFont("Helvetica", 10)
    for label, value in [(labels["sub"], doc["subtotal"]), (labels["tax"], doc["tax"]), (labels["total"], doc["total"])]:
        c.drawString(340, y, label)
        c.drawRightString(width - 48, y, f"{'USD ' if label == labels['total'] else ''}{value:,.2f}")
        y -= 16
    c.drawString(48, 60, "Payment terms: 30 days net. Currency: USD.")
    c.save()


def _to_scan(pdf_path: Path, png_path: Path, rng: random.Random) -> None:
    with pdfplumber.open(pdf_path) as pdf:
        img = pdf.pages[0].to_image(resolution=200).original.convert("RGB")
    if rng.random() < 0.5:
        img = img.rotate(rng.uniform(-1.2, 1.2), expand=True, fillcolor="white")
    if rng.random() < 0.5:
        img = ImageEnhance.Contrast(img).enhance(0.75).filter(ImageFilter.GaussianBlur(radius=0.6))
    img.save(png_path, format="PNG")
    pdf_path.unlink()


def _id(prefix: str, value: str) -> str:
    return f"{prefix}_{hashlib.sha256(value.encode()).hexdigest()[:10]}"


def main() -> None:
    if (SUITE_DIR / "manifest.json").exists():
        raise SystemExit("phase9_diverse already generated; it is evaluated once and not regenerated.")
    rng = random.Random(SEED)
    documents, procurement, suppliers, products = [], {}, [], []
    for family in range(FAMILIES):
        vendor = SUPPLIERS[family]
        sid = _id("sup", vendor)
        suppliers.append({"id": sid, "tenant_id": TENANT, "name": vendor, "aliases": []})
        catalog = []
        for n, name in enumerate(rng.sample(ITEMS, 8)):
            sku = SKU_STYLES[family % len(SKU_STYLES)](family * 10 + n)
            item = {"id": _id("prd", sid + sku), "sku": sku, "name": name}
            catalog.append(item)
            products.append({"id": item["id"], "tenant_id": TENANT, "name": name, "sku": sku,
                             "supplier_ids": [sid], "supplier_skus": {sid: sku}, "aliases": []})
        for idx in range(PER_FAMILY):
            doc = _build(rng, family, idx, catalog)
            digital = (idx + family) % 8 not in (1, 4, 6)
            rel = Path("holdout") / f"family_{family:02d}" / f"doc_{idx:02d}.{'pdf' if digital else 'png'}"
            out = SUITE_DIR / rel
            out.parent.mkdir(parents=True, exist_ok=True)
            pdf_path = out.with_suffix(".pdf")
            _draw(pdf_path, vendor, doc, family)
            if not digital:
                _to_scan(pdf_path, out, rng)

            lines, receipts = [], []
            for seq, row in enumerate(doc["ordered"]):
                line_id = f"pol_{doc['po']}_{seq}"
                lines.append({"id": line_id, "product_id": row["id"], "ordered_qty": str(row["qty"]),
                              "received_qty": str(row["qty"]), "previously_invoiced_qty": "0",
                              "unit_price": str(row["unit_price"]), "uom_code": "ea"})
                receipts.append({"id": f"grl_{doc['po']}_{seq}", "product_id": row["id"],
                                 "po_line_id": line_id, "received_qty": str(row["qty"])})
            procurement[doc["po"]] = {
                "purchase_order": {"id": f"po_{doc['po']}", "supplier_id": sid, "name": doc["po"],
                                   "currency": "USD", "lines": lines},
                "goods_receipts": [{"id": f"gr_{doc['po']}", "supplier_id": sid, "po_id": f"po_{doc['po']}",
                                    "lines": receipts}],
            }
            documents.append({
                "id": hashlib.sha256(rel.as_posix().encode()).hexdigest()[:16],
                "path": rel.as_posix(),
                "format": "digital_pdf" if digital else "synthetic_scan_png",
                "layout_family": f"family_{family:02d}",
                "table_structure": TABLES[(family // 4 + family) % len(TABLES)],
                "split": "diverse_holdout",
                "flags": [doc["defect"]] if doc["defect"] else [],
                "ground_truth": {
                    "document_type": "invoice", "vendor": vendor,
                    "document_number": doc["invoice_number"], "invoice_number": doc["invoice_number"],
                    "po_reference": doc["po"], "document_date": doc["iso_date"], "currency": "USD",
                    "subtotal": _money(doc["subtotal"]), "tax": _money(doc["tax"]), "total": _money(doc["total"]),
                    "line_items": [{"sku": r["sku"], "description": r["name"], "qty": r["qty"],
                                    "unit_price": r["unit_price"], "line_total": r["line_total"]}
                                   for r in doc["billed"]],
                },
            })

    def _write(name: str, payload: dict) -> None:
        (SUITE_DIR / name).write_text(json.dumps(payload, indent=2), encoding="utf-8")

    _write("manifest.json", {"schema_version": 1, "phase": "9_diverse_holdout", "seed": SEED,
                             "layout_families": FAMILIES, "total_documents": len(documents),
                             "documents": documents})
    _write("procurement_fixtures.json", {"by_po_reference": procurement})
    _write("matching_manifest.json", {"schema_version": 1, "tenant_id": TENANT,
                                      "catalog": {"suppliers": suppliers, "products": products}})
    print(f"documents={len(documents)} digital={sum(d['format'] == 'digital_pdf' for d in documents)} "
          f"invalid={sum(bool(d['flags']) for d in documents)}")


if __name__ == "__main__":
    main()
