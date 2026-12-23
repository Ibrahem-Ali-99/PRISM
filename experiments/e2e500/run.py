"""Drive the real PRISM path over HTTP, one invoice at a time, and write one ledger row each.

Usage: python run.py <cohort_dir> <ledger.jsonl>
Needs the API, a Celery worker, DATABASE_URL (read for exception codes) and PRISM_ODOO_URL/DB.
An invoice already in the ledger is never processed again.
"""

from __future__ import annotations

import json
import os
import sys
import time
import xmlrpc.client
from pathlib import Path

import httpx
from sqlalchemy import create_engine, text

API = os.environ.get("PRISM_API", "http://127.0.0.1:8597")
ODOO_URL, ODOO_DB = os.environ["PRISM_ODOO_URL"], os.environ["PRISM_ODOO_DB"]
assert ODOO_URL.endswith(":8599") and ":5545/" in os.environ["DATABASE_URL"], "temporary services only"
PREFIX = "/api/v1"


def login(client: httpx.Client, email: str) -> dict:
    r = client.post(f"{PREFIX}/auth/login", json={"email": email, "password": "ChangeMe123!"})
    r.raise_for_status()
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def detail(response: httpx.Response) -> str:
    try:
        return f"{response.status_code} {response.json().get('detail')}"
    except ValueError:
        return f"{response.status_code} {response.text[:200]}"


class Odoo:
    def __init__(self) -> None:
        self.uid = xmlrpc.client.ServerProxy(f"{ODOO_URL}/xmlrpc/2/common").authenticate(ODOO_DB, "admin", "admin", {})
        self.models = xmlrpc.client.ServerProxy(f"{ODOO_URL}/xmlrpc/2/object")

    def kw(self, model: str, method: str, args: list, **kwargs):
        return self.models.execute_kw(ODOO_DB, self.uid, "admin", model, method, args, kwargs)

    def bill(self, external_id: str) -> dict:
        bill = self.kw("account.move", "read", [[int(external_id.split(":")[-1])]],
                       fields=["state", "partner_id", "currency_id", "invoice_origin", "amount_untaxed",
                               "amount_tax", "amount_total", "invoice_line_ids"])[0]
        lines = self.kw("account.move.line", "read", [bill.pop("invoice_line_ids")],
                        fields=["product_id", "quantity", "price_unit", "price_subtotal", "purchase_line_id"])
        for line in lines:
            code = self.kw("product.product", "read", [[line["product_id"][0]]], fields=["default_code"])
            line["sku"] = code[0]["default_code"]
        bill["lines"] = lines
        return bill


def process(client, engine, odoo, cohort: Path, inv: dict, reviewer: dict, admin: dict) -> dict:
    row: dict = {"id": inv["id"], "kind": inv["kind"], "cleared": False}
    pdf = (cohort / "pdfs" / f"{inv['id']}.pdf").read_bytes()
    started = time.perf_counter()
    up = client.post(f"{PREFIX}/documents/upload", headers=reviewer,
                     files={"file": (f"{inv['id']}.pdf", pdf, "application/pdf")})
    if up.status_code != 200:
        return row | {"stopped": "upload", "error": detail(up)}
    doc = up.json()
    row |= {"document_id": doc["id"], "deduplicated": bool(doc.get("duplicate_ingestion"))}

    while doc["status"] not in {"ready", "failed"}:
        if time.perf_counter() - started > 120:
            return row | {"stopped": "extraction_timeout"}
        time.sleep(0.05)
        doc = client.get(f"{PREFIX}/documents/{doc['id']}", headers=reviewer).json()
    row["extraction_status"] = doc["status"]

    run = None
    if doc["status"] == "ready":
        response = client.post(f"{PREFIX}/reconciliation/documents/{doc['id']}/run", headers=reviewer)
        if response.status_code == 200:
            run = response.json()
        else:
            row["reconciliation_error"] = detail(response)
    row["seconds_to_result"] = round(time.perf_counter() - started, 3)

    doc = client.get(f"{PREFIX}/documents/{doc['id']}", headers=reviewer).json()
    payload = doc.get("review_payload") or {}
    fields = payload.get("fields") or {}
    row["extracted"] = {
        key: (fields.get(key) or {}).get("normalized") or (fields.get(key) or {}).get("value")
        for key in ("vendor", "invoice_number", "document_date", "po_reference", "currency", "subtotal", "tax", "total")
    }
    row["extracted_lines"] = [
        {k: line.get(k) for k in ("sku", "qty", "quantity", "unit_price", "line_total")}
        for line in payload.get("line_items") or []
    ]
    readiness = payload.get("approval_readiness") or {}
    row["readiness_reasons"] = readiness.get("reasons")
    row["ready_without_correction"] = bool(readiness.get("ready_for_approval_without_correction"))
    row["requires_human"] = bool(readiness.get("requires_human_intervention", True))
    if run:
        row["outcome"] = run["outcome"]
        with engine.connect() as db:
            row["exceptions"] = sorted(
                r[0] for r in db.execute(
                    text("select distinct reason_code from reconciliation_exceptions where reconciliation_run_id = :r"),
                    {"r": run["id"]},
                )
            )
    row["cleared"] = bool(run and run["outcome"] in {"passed", "warning"} and row["ready_without_correction"])
    if not row["cleared"]:
        return row

    submitted = client.post(f"{PREFIX}/approvals/reconciliation-runs/{run['id']}/submit", headers=reviewer)
    if submitted.status_code != 200:
        return row | {"stopped": "submit", "error": detail(submitted)}
    approved = client.post(f"{PREFIX}/approvals/{submitted.json()['id']}/approve", headers=admin)
    if approved.status_code != 200:
        return row | {"stopped": "approve", "error": detail(approved)}
    row["approved"] = True
    op_id = approved.json()["erp_operation_id"]
    for path in ("authorize", "retry"):
        response = client.post(f"{PREFIX}/integrations/erp-operations/{op_id}/{path}", headers=admin)
        if response.status_code != 200:
            return row | {"stopped": path, "error": detail(response)}

    deadline = time.perf_counter() + 180
    while True:
        ops = client.get(f"{PREFIX}/integrations/erp-operations", headers=admin).json()
        op = next(o for o in ops if o["id"] == op_id)
        if op["status"] == "succeeded" or (op["last_error"] and op["status"] != "processing"):
            break
        if time.perf_counter() > deadline:
            break
        time.sleep(0.1)
    row["seconds_to_bill"] = round(time.perf_counter() - started, 3)
    row["erp_status"], row["erp_error"] = op["status"], op["last_error"]
    if op["erp_external_id"]:
        row["bill_id"] = op["erp_external_id"]
        row["bill"] = odoo.bill(op["erp_external_id"])
    return row


def main(cohort: Path, ledger: Path) -> None:
    truth = json.loads((cohort / "truth.json").read_text(encoding="utf-8"))
    by_id = {i["id"]: i for i in truth["invoices"]}
    done = set()
    if ledger.exists():
        done = {json.loads(line)["id"] for line in ledger.read_text(encoding="utf-8").splitlines()}
    engine = create_engine(os.environ["DATABASE_URL"])
    odoo = Odoo()
    started = time.time()
    with httpx.Client(base_url=API, timeout=180) as client, ledger.open("a", encoding="utf-8") as out:
        reviewer = login(client, "reviewer@prism-demo.example.com")
        admin = login(client, "admin@prism-demo.example.com")
        if not done:
            for name in ("catalog", "purchases"):
                sync = client.post(f"{PREFIX}/integrations/sync/{name}", headers=admin).json()
                print(f"sync {name}: {sync}", flush=True)
                assert sync["status"] == "succeeded"
        for number, invoice_id in enumerate(truth["order"], start=1):
            if invoice_id in done:
                continue
            try:
                row = process(client, engine, odoo, cohort, by_id[invoice_id], reviewer, admin)
            except Exception as exc:  # noqa: BLE001 - a failure is a result, not a reason to retry
                row = {"id": invoice_id, "kind": by_id[invoice_id]["kind"], "cleared": False,
                       "stopped": "harness_exception", "error": repr(exc)[:500]}
            row["sequence"] = number
            out.write(json.dumps(row) + "\n")
            out.flush()
            if number % 50 == 0:
                print(f"  {number}/{len(truth['order'])} processed ({time.time() - started:.0f}s)", flush=True)
    print(f"done in {time.time() - started:.0f}s")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
