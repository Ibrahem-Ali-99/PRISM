"""Synthetic digital PDF invoices with matching purchase orders and receipts.

Usage: python generate.py <out_dir> <seed> <valid> <per_defect> <tag>
Writes pdfs/, truth.json and hashes.json. Deterministic for a given seed.

Layouts are two that the extractors were developed against: the numbered "Line items" list
and the "Description | SKU | Qty | Unit | Amount" pipe table. Amounts are printed without
thousands separators, and tax is computed once on the subtotal, as the repository's own
generators do.
"""

from __future__ import annotations

import hashlib
import json
import random
import sys
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

DEFECTS = ["wrong_price", "wrong_quantity", "wrong_total", "duplicate_invoice", "billed_over_received"]
SUPPLIER_STEMS = [
    "Kettleworth", "Marrowgate", "Haverbrook", "Brackenfield", "Ostrander", "Pennistone", "Quillfeather",
    "Stavanger Ridge", "Ulverton", "Wexcombe", "Ambergate", "Corriston", "Dunmarrow", "Eldersby", "Farthingale",
    "Glenmorrow", "Hartsop", "Ivybridge Crown", "Jessop Vale", "Kilbracken", "Longstaff", "Millbeck", "Norwood Sett",
    "Oxenholme", "Pickering Holt", "Ravensworth", "Selkirk Moor", "Thornaby", "Wickersley", "Yarnfield",
]
TRADES = ["Bearings", "Hydraulics", "Fasteners", "Drives", "Controls", "Pipework"]
# name, unit price range, quantity range
ITEMS = [
    ("Deep groove ball bearing", (4.20, 96.00), (4, 120)), ("Spherical roller bearing", (68.00, 640.00), (2, 24)),
    ("Hydraulic cylinder seal kit", (18.50, 210.00), (2, 40)), ("Gear pump assembly", (240.00, 1850.00), (1, 8)),
    ("Hex head bolt M16 box", (9.80, 64.00), (5, 200)), ("Stud anchor set", (14.00, 88.00), (5, 80)),
    ("Three phase motor", (310.00, 2400.00), (1, 6)), ("Variable speed drive", (420.00, 1980.00), (1, 6)),
    ("Proximity sensor", (22.00, 145.00), (2, 60)), ("Programmable relay", (95.00, 520.00), (1, 20)),
    ("Stainless ball valve", (36.00, 390.00), (2, 48)), ("Flanged pipe spool", (120.00, 940.00), (1, 16)),
    ("Coupling insert", (6.40, 48.00), (4, 100)), ("V belt matched pair", (17.00, 130.00), (2, 40)),
]
CENT = Decimal("0.01")


def money(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def build_suppliers(rng: random.Random, tag: str, count: int) -> list[dict]:
    suppliers = []
    for i in range(count):
        code = f"{tag}{i:02d}"
        products = []
        for n, (name, price, qty) in enumerate(rng.sample(ITEMS, 12)):
            products.append(
                {
                    "sku": f"SKU-{code}-{n:03d}",
                    "name": f"{name} {code}-{n:02d}",
                    "price": str(money(Decimal(str(rng.uniform(*price))))),
                    "qty_range": qty,
                }
            )
        suffix = f" {tag}" if tag != "V" else ""
        suppliers.append(
            {
                "code": code,
                "name": f"{SUPPLIER_STEMS[i]} {TRADES[i % len(TRADES)]} Ltd{suffix}",
                "tax_rate": ["0", "5", "8.25", "20"][i % 4],
                "layout": "numbered" if i % 2 == 0 else "pipe",
                "products": products,
            }
        )
    return suppliers


def build_lines(rng: random.Random, supplier: dict) -> list[dict]:
    lines = []
    for product in rng.sample(supplier["products"], rng.randint(3, 7)):
        qty = rng.randint(*product["qty_range"])
        lines.append(
            {
                "sku": product["sku"],
                "description": product["name"],
                "ordered": qty,
                "received": qty,
                "po_price": product["price"],
                "qty": qty,
                "unit_price": product["price"],
            }
        )
    return lines


def under_receive(rng: random.Random, line: dict) -> None:
    if line["ordered"] < 3:
        line["ordered"] = line["qty"] = rng.randint(3, 12)
    line["received"] = max(1, int(line["ordered"] * rng.uniform(0.3, 0.8)))


def finish(invoice: dict, tax_rate: str) -> None:
    for line in invoice["lines"]:
        line["line_total"] = str(money(Decimal(line["qty"]) * Decimal(line["unit_price"])))
    subtotal = sum((Decimal(line["line_total"]) for line in invoice["lines"]), Decimal(0))
    tax = money(subtotal * Decimal(tax_rate) / 100)
    invoice["subtotal"], invoice["tax"] = str(money(subtotal)), str(tax)
    invoice["total"] = str(money(subtotal + tax))


def render(invoice: dict) -> list[str]:
    body = [
        "TAX INVOICE",
        f"Vendor: {invoice['vendor']}",
        f"Date: {invoice['date']}",
        f"Invoice #: {invoice['invoice_number']}",
        f"PO Reference: {invoice['po_reference']}",
        "",
    ]
    if invoice["layout"] == "pipe":
        body.append("Description | SKU | Qty | Unit | Amount")
        for ln in invoice["lines"]:
            body.append(
                f"{ln['description'][:36]} | {ln['sku']} | {ln['qty']} | ${ln['unit_price']} | ${ln['line_total']}"
            )
    else:
        body.append("Line items:")
        for i, ln in enumerate(invoice["lines"], start=1):
            body.append(f"{i}. {ln['sku']}  Qty {ln['qty']}  Unit ${ln['unit_price']}  Total ${ln['line_total']}")
    body += [
        "",
        f"Subtotal: ${invoice['subtotal']}",
        f"Tax ({invoice['tax_rate']}%): ${invoice['tax']}",
        f"Total Due: ${invoice['total']} USD",
    ]
    return body


def write_pdf(path: Path, body: list[str], title: str) -> None:
    c = canvas.Canvas(str(path), pagesize=letter, invariant=1)
    c.setTitle(title)
    y = letter[1] - 54
    for line in body:
        if len(line) > 98:
            raise ValueError(f"line would be truncated: {line}")
        c.drawString(48, y, line)
        y -= 13
    c.save()


def main(out: Path, seed: int, valid: int, per_defect: int, tag: str) -> None:
    rng = random.Random(seed)
    suppliers = build_suppliers(rng, tag, min(30, max(2, valid // 10)))
    originals = valid + per_defect * (len(DEFECTS) - 1)
    kinds = ["valid"] * valid + [d for d in DEFECTS if d != "duplicate_invoice" for _ in range(per_defect)]
    rng.shuffle(kinds)
    partial = set(rng.sample([i for i, k in enumerate(kinds) if k == "valid"], valid // 5))

    invoices = []
    for index in range(originals):
        supplier = suppliers[index % len(suppliers)]
        kind = kinds[index]
        inv = {
            "id": f"{tag}-{index:04d}",
            "kind": kind,
            "partial_delivery": index in partial,
            "vendor": supplier["name"],
            "supplier_code": supplier["code"],
            "layout": supplier["layout"],
            "tax_rate": supplier["tax_rate"],
            "invoice_number": f"INV-{supplier['code']}-{rng.randint(10000, 99999)}-{index:04d}",
            "po_reference": f"PO-{tag}-{index:05d}",
            "date": f"2026-{rng.randint(1, 11):02d}-{rng.randint(1, 28):02d}",
            "currency": "USD",
            "lines": build_lines(rng, supplier),
        }
        line = rng.choice(inv["lines"])
        if index in partial:
            under_receive(rng, line)
            line["qty"] = line["received"]
        if kind == "wrong_price":
            line["unit_price"] = str(money(Decimal(line["po_price"]) * Decimal(str(rng.uniform(1.03, 1.15)))))
        elif kind == "wrong_quantity":
            line["qty"] = line["ordered"] + max(1, int(line["ordered"] * rng.uniform(0.05, 0.3)))
        elif kind == "billed_over_received":
            under_receive(rng, line)
            line["qty"] = line["ordered"]
        finish(inv, supplier["tax_rate"])
        if kind == "wrong_total":
            inv["total"] = str(money(Decimal(inv["total"]) + Decimal(str(rng.uniform(2, 500)))))
        invoices.append(inv)

    # A resubmitted invoice: same visible content as a valid one, different file bytes.
    for n, source in enumerate(rng.sample([i for i in invoices if i["kind"] == "valid"], per_defect)):
        invoices.append({**source, "id": f"{tag}-D{n:03d}", "kind": "duplicate_invoice", "duplicate_of": source["id"]})

    order = [i["id"] for i in invoices]
    rng.shuffle(order)
    for inv in invoices:  # a duplicate always arrives after its original
        if inv["kind"] == "duplicate_invoice":
            a, b = order.index(inv["duplicate_of"]), order.index(inv["id"])
            if b < a:
                order[a], order[b] = order[b], order[a]

    (out / "pdfs").mkdir(parents=True, exist_ok=True)
    hashes = {}
    for inv in invoices:
        path = out / "pdfs" / f"{inv['id']}.pdf"
        write_pdf(path, render(inv), inv["id"])
        hashes[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
    truth = {"seed": seed, "tag": tag, "suppliers": suppliers, "invoices": invoices, "order": order}
    (out / "truth.json").write_text(json.dumps(truth, indent=1), encoding="utf-8")
    (out / "hashes.json").write_text(json.dumps(hashes, indent=1, sort_keys=True), encoding="utf-8")
    assert len(set(hashes.values())) == len(hashes), "two files are byte-identical"
    print(f"{len(invoices)} invoices, {originals} purchase orders, {len(suppliers)} suppliers -> {out}")


if __name__ == "__main__":
    main(Path(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]), sys.argv[5])
