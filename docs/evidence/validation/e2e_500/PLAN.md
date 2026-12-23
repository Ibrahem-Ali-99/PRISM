# End-to-end validation on 500 synthetic invoices: frozen plan

Written and committed before any of the 500 invoices was processed. Product code under test:
`origin/main` at `2067132`, unchanged. No tolerance, extraction rule or setting is changed.

## Cohort

- Generator `experiments/e2e500/generate.py`, seed **830517**, tag `V`: 30 new supplier names.
- 500 digital PDFs: 400 valid and 100 with one planted error each, 20 per type.
- 3 to 7 lines per invoice, industrial items, US dollars.
- 480 purchase orders with receipts in a new Odoo 18 database (the 20 duplicates reuse one).
- 80 valid invoices are partial deliveries that bill exactly what was received.
- Supplier tax rates 0, 5, 8.25 or 20%, set as the tax on the purchase order lines. The invoice
  computes tax once on the subtotal. Odoo keeps its default rounding (per line).

| Planted error | What differs |
|---|---|
| wrong_price | one unit price 3 to 15% above the purchase order; totals consistent with it |
| wrong_quantity | one quantity 5 to 30% (at least 1) above the ordered quantity, fully received |
| wrong_total | the printed total due is 2 to 500 above subtotal plus tax |
| duplicate_invoice | same content as a valid invoice, different file bytes, uploaded after it |
| billed_over_received | the order was partly received; the invoice bills the ordered quantity |

## Supported layouts

Two layouts the extractors were developed against: the numbered "Line items" list and the
`Description | SKU | Qty | Unit | Amount` pipe table. Two other familiar layouts are left out:
the tab layout (ReportLab draws a tab as a box) and the compact layout (its rule matches only
SKUs beginning `P8-`). Unseen layouts and scans are out of scope.

## Path

Upload over HTTP, Celery extraction and matching, reconciliation, submit by a reviewer, approval
by a different admin, authorization, worker writes the Odoo draft bill, harness reads it back.
One invoice at a time, one worker. Catalog and purchases are synced once, before the first upload.
Nothing is corrected or matched by hand.

## Definitions

- **Cleared**: the product reports `ready_for_approval_without_correction` and the reconciliation
  outcome is `passed` or `warning`. Only cleared invoices are submitted and approved.
- **Planted error caught**: the invoice is not cleared. Also reported: whether an exception names
  the planted error, and whether a reviewer could still submit it.
- **Field correct**: equals the answer exactly (amounts compared as numbers).
- **Line cell correct**: SKU, quantity, unit price and line total, lines paired by SKU.
- **Bill exact**: draft state; untaxed, tax and total equal to the cent; same lines, supplier,
  currency and purchase order.
- **Time**: from sending the upload to receiving the reconciliation result, seen by the client.
- Scored once. A failed invoice is recorded, not retried. No second seed.

## Smoke test (seed 1111, 10 invoices, separate databases)

The harness ran end to end and needed no fix after it. It showed one extraction error: in the
pipe layout the quantity `223` was read as `2.23`. It is left as it is, and neither the generator
nor the product was changed because of it. Quantities of 100 or more in that layout are expected
to fail in the 500.
