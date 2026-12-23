"""Create the sample invoices for the static preview and put them through the real pipeline.

    python scripts/build_showcase_cases.py make <dir>   # PDFs and truth.json
    python experiments/e2e500/seed_odoo.py <dir>        # purchase orders and receipts in a temporary Odoo
    python scripts/build_showcase_cases.py run <dir>    # upload, reconcile, approve and send

Needs an empty PRISM database, the API, a worker and a temporary Odoo 18. Every case states where it
should end up; the run stops if the pipeline disagrees, so no result is ever edited by hand.
"""

from __future__ import annotations

import json
import os
import sys
import time
import xmlrpc.client
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import httpx
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

TENANT = "Northfield Manufacturing"
PASSWORD = "ChangeMe123!"
ADMIN = ("sarah.mitchell@northfield.example.com", "Sarah Mitchell")
REVIEWER = ("daniel.reyes@northfield.example.com", "Daniel Reyes")

SUPPLIERS = {
    "CBC": ("Caldwell Bearing Co", "8.25"),
    "MHY": ("Meridian Hydraulics Ltd", "8.25"),
    "HFS": ("Harbor Fastener Supply", "5"),
    "SCI": ("Summit Controls Inc", "8.25"),
    "NDS": ("Northgate Drive Systems", "20"),
    "RPW": ("Ridgeway Pipework Ltd", "5"),
}
# sku, description, unit price
PRODUCTS = {
    "CBC": [("SKU-CBC-6205", "Deep groove bearing 6205-2RS", "12.40"), ("SKU-CBC-22212", "Spherical roller bearing 22212", "184.50"),
            ("SKU-CBC-UCP208", "Pillow block unit UCP208", "38.75")],
    "MHY": [("SKU-MHY-GP14", "Gear pump assembly 14cc", "642.00"), ("SKU-MHY-SK50", "Cylinder seal kit 50mm", "47.90"),
            ("SKU-MHY-HA34", "Hose assembly 3/4in", "63.20")],
    "HFS": [("SKU-HFS-M1660", "Hex bolt M16x60 box", "28.60"), ("SKU-HFS-SA12", "Stud anchor set M12", "41.25"),
            ("SKU-HFS-NW16", "Nyloc nut M16 box", "14.80")],
    "SCI": [("SKU-SCI-PR24", "Programmable relay 24V", "238.00"), ("SKU-SCI-PX18", "Proximity sensor M18", "54.30"),
            ("SKU-SCI-TB40", "Terminal block pack 40A", "22.15")],
    "NDS": [("SKU-NDS-VSD22", "Variable speed drive 2.2kW", "915.00"), ("SKU-NDS-M15", "Three phase motor 1.5kW", "486.00"),
            ("SKU-NDS-VB95", "V belt matched pair SPZ950", "33.40")],
    "RPW": [("SKU-RPW-BV50", "Stainless ball valve 2in", "128.50"), ("SKU-RPW-FS100", "Flanged spool DN100", "342.00"),
            ("SKU-RPW-GK100", "Gasket set DN100", "19.60")],
}
# key, supplier, invoice number, PO number, date, lines of (product, ordered, received, billed, billed price or None)
CASES = [
    ("sent_bearings", "CBC", "CBC-10482", "00411", "2026-11-03", [(0, 200, 200, 200, None), (1, 12, 12, 12, None), (2, 40, 40, 40, None)]),
    ("sent_hydraulics", "MHY", "MHY-58219", "00418", "2026-11-09", [(0, 4, 4, 4, None), (1, 30, 30, 30, None)]),
    ("approved", "HFS", "HFS-33107", "00423", "2026-11-12", [(0, 120, 120, 120, None), (1, 60, 60, 60, None), (2, 150, 150, 150, None)]),
    ("awaiting_approval", "SCI", "SCI-7741", "00431", "2026-11-18", [(0, 8, 8, 8, None), (1, 36, 36, 36, None)]),
    ("matched", "RPW", "RPW-20964", "00436", "2026-11-23", [(0, 24, 24, 24, None), (1, 10, 6, 6, None), (2, 40, 40, 40, None)]),
    ("short_delivery", "MHY", "MHY-58377", "00447", "2026-12-02", [(2, 60, 38, 60, None), (1, 20, 20, 20, None)]),
    ("wrong_total", "CBC", "CBC-10611", "00452", "2026-12-07", [(0, 100, 100, 100, None), (2, 16, 16, 16, None)]),
    ("price_difference", "NDS", "NDS-4418", "00440", "2026-11-27", [(0, 3, 3, 3, "987.00"), (2, 20, 20, 20, None)]),
]
WRONG_TOTAL_ADDS = Decimal("120.00")
EXPECT = {
    "sent_bearings": "passed", "sent_hydraulics": "passed", "approved": "passed", "awaiting_approval": "passed",
    "matched": "passed", "price_difference": "held", "short_delivery": "held", "wrong_total": "held", "duplicate": "held",
}
# How far each matched case is taken.
STOP = {"sent_bearings": "sent", "sent_hydraulics": "sent", "approved": "approved", "awaiting_approval": "submitted"}


def money(value: Decimal) -> str:
    return str(value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def invoice_for(case: tuple) -> dict:
    key, code, number, po, date, specs = case
    name, rate = SUPPLIERS[code]
    lines = []
    for product, ordered, received, billed, price in specs:
        sku, description, po_price = PRODUCTS[code][product]
        unit = price or po_price
        lines.append({"sku": sku, "description": description, "ordered": ordered, "received": received,
                      "po_price": po_price, "qty": billed, "unit_price": unit, "line_total": money(Decimal(billed) * Decimal(unit))})
    subtotal = sum(Decimal(line["line_total"]) for line in lines)
    tax = Decimal(money(subtotal * Decimal(rate) / 100))
    total = subtotal + tax + (WRONG_TOTAL_ADDS if key == "wrong_total" else 0)
    return {"id": key, "kind": key, "vendor": name, "supplier_code": code, "tax_rate": rate, "invoice_number": number,
            "po_reference": f"PO-2026-{po}", "date": date, "lines": lines, "subtotal": money(subtotal), "tax": money(tax),
            "total": money(total), "filename": f"{code}-invoice-{number}.pdf"}


def write_pdf(path: Path, inv: dict, copy: bool = False) -> None:
    width, height = letter
    pdf = canvas.Canvas(str(path), pagesize=letter, invariant=1)
    pdf.setTitle(f"{inv['vendor']} {inv['invoice_number']}{' copy' if copy else ''}")
    y = height - 64

    def line(text: str, font: str = "Helvetica", size: int = 11, gap: int = 17) -> None:
        nonlocal y
        pdf.setFont(font, size)
        pdf.drawString(56, y, text)
        y -= gap

    line("TAX INVOICE", "Helvetica-Bold", 18, 30)
    line(f"Vendor: {inv['vendor']}", "Helvetica-Bold", 12)
    line(f"Date: {inv['date']}")
    line(f"Invoice #: {inv['invoice_number']}")
    line(f"PO Reference: {inv['po_reference']}", gap=30)
    line("Line items:", "Helvetica-Bold")
    for n, ln in enumerate(inv["lines"], start=1):
        line(f"{n}. {ln['sku']}  Qty {ln['qty']}  Unit ${ln['unit_price']}  Total ${ln['line_total']}", gap=15)
        pdf.setFillGray(0.4)
        line(f"     {ln['description']}", size=9, gap=18)
        pdf.setFillGray(0)
    y -= 12
    line(f"Subtotal: ${inv['subtotal']}")
    line(f"Tax ({inv['tax_rate']}%): ${inv['tax']}")
    line(f"Total Due: ${inv['total']} USD", "Helvetica-Bold", 13)
    pdf.setFillGray(0.6)
    pdf.setFont("Helvetica", 7)
    pdf.drawRightString(width - 56, 36, "Sample document")
    pdf.save()


def make(out: Path) -> None:
    (out / "pdfs").mkdir(parents=True, exist_ok=True)
    invoices = [invoice_for(case) for case in CASES]
    for inv in invoices:
        write_pdf(out / "pdfs" / inv["filename"], inv)
    # The first invoice sent a second time: same content, different file.
    original = invoices[0]
    duplicate = {**original, "id": "duplicate", "kind": "duplicate_invoice", "duplicate_of": original["id"],
                 "filename": f"CBC-invoice-{original['invoice_number']}-resent.pdf"}
    write_pdf(out / "pdfs" / duplicate["filename"], duplicate, copy=True)
    suppliers = [{"code": code, "name": name, "products": [{"sku": s, "name": d} for s, d, _ in PRODUCTS[code]]}
                 for code, (name, _) in SUPPLIERS.items()]
    # Uploaded second; the price difference comes last so the preview opens on a line comparison.
    truth = {"tag": "2026", "suppliers": suppliers, "invoices": [original, duplicate, *invoices[1:]]}
    (out / "truth.json").write_text(json.dumps(truth, indent=1), encoding="utf-8")
    print(f"{len(truth['invoices'])} invoices -> {out}")


def create_users() -> None:
    from prism_api.db import SessionLocal
    from prism_api.models import Tenant, User, UserRole
    from prism_api.security import hash_password

    with SessionLocal() as db:
        assert not db.query(User).count(), "the database must be empty"
        tenant = Tenant(name=TENANT)
        db.add(tenant)
        db.flush()
        for (email, name), role in ((ADMIN, UserRole.ADMIN), (REVIEWER, UserRole.REVIEWER)):
            db.add(User(tenant_id=tenant.id, email=email, full_name=name, role=role, password_hash=hash_password(PASSWORD)))
        db.commit()


def run(cohort: Path) -> None:
    url, database = os.environ["PRISM_ODOO_URL"], os.environ["PRISM_ODOO_DB"]
    assert url.endswith(":8599"), "only the temporary Odoo may be used"
    api = os.environ.get("PRISM_API", "http://127.0.0.1:8597")
    uid = xmlrpc.client.ServerProxy(f"{url}/xmlrpc/2/common").authenticate(database, "admin", "admin", {})
    xmlrpc.client.ServerProxy(f"{url}/xmlrpc/2/object").execute_kw(
        database, uid, "admin", "res.company", "write", [[1], {"name": TENANT}])
    create_users()
    truth = json.loads((cohort / "truth.json").read_text(encoding="utf-8"))

    with httpx.Client(base_url=f"{api}/api/v1", timeout=180) as client:
        def call(method: str, path: str, who: dict, **kwargs):
            response = client.request(method, path, headers=who, **kwargs)
            assert response.status_code == 200, f"{method} {path}: {response.status_code} {response.text[:300]}"
            return response.json()

        def login(email: str) -> dict:
            body = client.post("/auth/login", json={"email": email, "password": PASSWORD}).json()
            return {"Authorization": f"Bearer {body['access_token']}"}

        admin, reviewer = login(ADMIN[0]), login(REVIEWER[0])
        for name in ("catalog", "purchases"):
            assert call("POST", f"/integrations/sync/{name}", admin)["status"] == "succeeded"

        for inv in truth["invoices"]:
            pdf = (cohort / "pdfs" / inv["filename"]).read_bytes()
            doc = call("POST", "/documents/upload", reviewer, files={"file": (inv["filename"], pdf, "application/pdf")})
            deadline = time.time() + 120
            while doc["status"] not in {"ready", "failed"}:
                assert time.time() < deadline, f"{inv['id']}: not processed"
                time.sleep(0.2)
                doc = call("GET", f"/documents/{doc['id']}", reviewer)
            assert doc["status"] == "ready", f"{inv['id']}: {doc['status']}"
            result = call("POST", f"/reconciliation/documents/{doc['id']}/run", reviewer)
            doc = call("GET", f"/documents/{doc['id']}", reviewer)
            readiness = (doc.get("review_payload") or {}).get("approval_readiness") or {}
            cleared = result["outcome"] in {"passed", "warning"} and bool(readiness.get("ready_for_approval_without_correction"))
            got = result["outcome"] if cleared else "held"
            print(f"{inv['id']:18} outcome={result['outcome']:8} cleared={cleared} {readiness.get('reasons') or ''}")
            assert got == EXPECT[inv["id"]], f"{inv['id']}: expected {EXPECT[inv['id']]}, got {got}"

            stop = STOP.get(inv["id"])
            if not stop:
                continue
            approval = call("POST", f"/approvals/reconciliation-runs/{result['id']}/submit", reviewer)
            if stop == "submitted":
                continue
            operation = call("POST", f"/approvals/{approval['id']}/approve", admin)["erp_operation_id"]
            if stop == "approved":
                continue
            call("POST", f"/integrations/erp-operations/{operation}/authorize", admin)
            call("POST", f"/integrations/erp-operations/{operation}/retry", admin)
            deadline = time.time() + 120
            while True:
                op = next(o for o in call("GET", "/integrations/erp-operations", admin) if o["id"] == operation)
                if op["status"] == "succeeded":
                    print(f"{'':18} sent to Odoo: {op['erp_external_id']}")
                    break
                assert time.time() < deadline, f"{inv['id']}: {op['status']} {op['last_error']}"
                time.sleep(0.2)


if __name__ == "__main__":
    {"make": make, "run": run}[sys.argv[1]](Path(sys.argv[2]))
