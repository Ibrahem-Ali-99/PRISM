"""Score a ledger against the frozen truth. Reads files only; safe to re-run.

Usage: python score.py <cohort_dir> <ledger.jsonl> <summary.json>
"""

from __future__ import annotations

import json
import math
import sys
from collections import Counter
from decimal import Decimal, InvalidOperation
from pathlib import Path

FIELDS = ["vendor", "invoice_number", "document_date", "po_reference", "currency", "subtotal", "tax", "total"]
MONEY_FIELDS = {"subtotal", "tax", "total"}
# Exception codes (or readiness reasons) that name the planted error itself.
EXPECTED = {
    "wrong_price": ("price_discrepancy",),
    "wrong_quantity": ("overbilling", "quantity_discrepancy"),
    "wrong_total": ("total_mismatch", "financial_totals_inconsistent"),
    "duplicate_invoice": ("duplicate",),
    "billed_over_received": ("overbilling", "quantity_discrepancy"),
}


def num(value: object) -> Decimal | None:
    try:
        return Decimal(str(value).replace(",", ""))
    except (InvalidOperation, TypeError):
        return None


def cents(value: object) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.01"))


def percentile(values: list[float], p: float) -> float:
    ordered = sorted(values)
    return ordered[max(0, math.ceil(p * len(ordered)) - 1)]


def line_cells(truth: list[dict], got: list[dict]) -> tuple[int, int, int, bool]:
    """(correct cells, expected cells, extracted cells, all exact). Lines are paired by SKU."""
    by_sku = {line.get("sku"): line for line in got}
    correct = 0
    for line in truth:
        found = by_sku.get(line["sku"])
        if not found:
            continue
        qty = found.get("qty") if found.get("qty") is not None else found.get("quantity")
        correct += 1
        correct += num(qty) == Decimal(line["qty"])
        correct += num(found.get("unit_price")) == Decimal(line["unit_price"])
        correct += num(found.get("line_total")) == Decimal(line["line_total"])
    expected, extracted = 4 * len(truth), 4 * len(got)
    return correct, expected, extracted, correct == expected == extracted


def bill_matches(inv: dict, bill: dict) -> list[str]:
    wrong = []
    for label, got, want in (("untaxed", bill["amount_untaxed"], inv["subtotal"]),
                             ("tax", bill["amount_tax"], inv["tax"]), ("total", bill["amount_total"], inv["total"])):
        if cents(got) != cents(want):
            wrong.append(label)
    got_lines = sorted((ln["sku"], cents(ln["quantity"]), cents(ln["price_unit"]), cents(ln["price_subtotal"]))
                       for ln in bill["lines"])
    want_lines = sorted((ln["sku"], cents(ln["qty"]), cents(ln["unit_price"]), cents(ln["line_total"]))
                        for ln in inv["lines"])
    if got_lines != want_lines:
        wrong.append("lines")
    if bill["currency_id"][1] != inv["currency"]:
        wrong.append("currency")
    if bill["partner_id"][1] != inv["vendor"]:
        wrong.append("supplier")
    if bill["invoice_origin"] != inv["po_reference"]:
        wrong.append("purchase_order")
    if bill["state"] != "draft":
        wrong.append("state")
    return wrong


def main(cohort: Path, ledger: Path, out: Path) -> None:
    truth = json.loads((cohort / "truth.json").read_text(encoding="utf-8"))
    invoices = {i["id"]: i for i in truth["invoices"]}
    rows = [json.loads(line) for line in ledger.read_text(encoding="utf-8").splitlines()]
    assert sorted(r["id"] for r in rows) == sorted(invoices), "ledger does not cover every invoice exactly once"

    field_ok, correct, expected, extracted, exact_docs = Counter(), 0, 0, 0, 0
    by_layout: dict[str, Counter] = {}
    for row in rows:
        inv = invoices[row["id"]]
        got = row.get("extracted") or {}
        ok = {}
        for field in FIELDS:
            want = inv["date" if field == "document_date" else field]
            value = got.get(field)
            ok[field] = num(value) == Decimal(want) if field in MONEY_FIELDS else str(value) == str(want)
            field_ok[field] += ok[field]
        c, e, x, exact = line_cells(inv["lines"], row.get("extracted_lines") or [])
        correct, expected, extracted = correct + c, expected + e, extracted + x
        exact_docs += exact and all(ok.values())
        layout = by_layout.setdefault(inv["layout"], Counter())
        layout.update(invoices=1, fields_and_lines_exact=int(exact and all(ok.values())), line_cells_correct=c,
                      line_cells=e, valid=int(inv["kind"] == "valid"),
                      valid_cleared=int(inv["kind"] == "valid" and row["cleared"]))

    valid = [r for r in rows if r["kind"] == "valid"]
    invalid = [r for r in rows if r["kind"] != "valid"]
    caught = {}
    for kind, names in EXPECTED.items():
        group = [r for r in invalid if r["kind"] == kind]
        named = [
            r for r in group if not r["cleared"]
            and any(n in reason for n in names for reason in (r.get("exceptions") or []) + (r.get("readiness_reasons") or []))
        ]
        caught[kind] = {"planted": len(group), "not_cleared": sum(not r["cleared"] for r in group),
                        "named_the_error": len(named),
                        "a_reviewer_could_still_submit": sum(
                            not r["cleared"] and r.get("outcome") in {"passed", "warning"} and not r.get("requires_human", True)
                            for r in group)}

    billed = [r for r in rows if r.get("bill")]
    differences = {r["id"]: bill_matches(invoices[r["id"]], r["bill"]) for r in billed}
    exact_bills = [r for r in billed if not differences[r["id"]]]
    times = [r["seconds_to_result"] for r in rows if "seconds_to_result" in r]
    bill_times = [r["seconds_to_bill"] for r in rows if "seconds_to_bill" in r]
    summary = {
        "invoices": len(rows),
        "valid": len(valid),
        "planted_errors": len(invalid),
        "key_fields_correct": {f: f"{field_ok[f]}/{len(rows)}" for f in FIELDS},
        "key_fields_total": f"{sum(field_ok.values())}/{len(FIELDS) * len(rows)}",
        "line_cells_correct": f"{correct}/{expected}",
        "line_cells_extracted": extracted,
        "invoices_fully_correct": f"{exact_docs}/{len(rows)}",
        "planted_errors_caught": caught,
        "invalid_wrongly_cleared": sum(r["cleared"] for r in invalid),
        "valid_cleared_without_correction": sum(r["cleared"] for r in valid),
        "valid_approved": sum(bool(r.get("approved")) for r in valid),
        "draft_bills_created": len(billed),
        "draft_bills_exact_to_the_cent": len(exact_bills),
        "draft_bills_different": {k: v for k, v in differences.items() if v},
        "total_value_of_exact_bills_usd": str(sum((cents(invoices[r["id"]]["total"]) for r in exact_bills), Decimal(0))),
        "bills_for_invalid_invoices": sum(r["kind"] != "valid" for r in billed),
        "approved_but_no_bill": dict(Counter(
            (r.get("erp_error") or r.get("error") or "no error recorded").split(":")[0:2][0]
            for r in rows if r.get("approved") and not r.get("bill"))),
        "valid_not_cleared_reasons": dict(Counter(
            reason for r in valid if not r["cleared"]
            for reason in ((r.get("exceptions") or []) + (r.get("readiness_reasons") or []) or [r.get("stopped") or "no reason"])
        ).most_common()),
        "stopped": dict(Counter(r["stopped"] for r in rows if r.get("stopped"))),
        "by_layout": {k: dict(v) for k, v in by_layout.items()},
        "seconds_upload_to_result": {"n": len(times), "median": percentile(times, 0.5), "p95": percentile(times, 0.95),
                                     "max": max(times)},
        "seconds_upload_to_bill": {"n": len(bill_times), "median": percentile(bill_times, 0.5),
                                   "p95": percentile(bill_times, 0.95)} if bill_times else None,
    }
    out.write_text(json.dumps(summary, indent=1), encoding="utf-8")
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]))
