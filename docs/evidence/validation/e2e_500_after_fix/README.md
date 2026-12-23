# Second 500-invoice run, after the fixes (2026-12-23)

**Run after fixing the two defects the [first run](../e2e_500/README.md) found.** It shows that
the fixes hold on new data. It is not a blind test of unknown defects: same generator, layouts and
planted errors, new seed and suppliers. The [plan](PLAN.md) and answers were committed before
processing, and the set was scored once.

## Both runs

| Measure | First run (before the fixes) | Second run (after the fixes) |
|---|---|---|
| Key fields read correctly | 4000 / 4000 | **3992 / 4000** (one invoice never processed) |
| Line item cells read correctly | 10060 / 10112 | 9876 / 9900 (the 24 missing are that invoice) |
| Invoices with every field and line correct | 450 / 500 | 499 / 500 |
| Planted errors caught, all five types | 100 / 100 | 100 / 100 |
| of which on a correctly read document | 89 | 100 |
| Wrong prices a reviewer could still submit | 18 / 20 | 20 / 20 |
| Invalid invoices wrongly cleared | 0 / 100 | 0 / 100 |
| Valid invoices cleared with no correction | 361 / 400 | 399 / 400 |
| Cleared invoices refused at the Odoo write | 118 / 361 | 0 / 399 |
| Draft bills matching to the cent | 243 / 243 | 399 / 399 |
| Total value of those bills (different data) | USD 4,085,863.68 | USD 7,335,915.79 |
| Valid invoices that ended as a correct bill, untouched | 243 / 400 | 399 / 400 |
| Upload to result, median / p95 | 0.163 s / 0.181 s (n=500) | 0.105 s / 0.176 s (n=499) |
| Upload to draft bill, median / p95 | 1.23 s / 1.43 s | 1.16 s / 1.36 s |

A separate read of Odoo found 399 vendor bills, all draft, with the same total. 130 of them needed
Odoo's per-line tax figure corrected to the invoice's, and 104 billed lines had a quantity of 100
or more: the two cases that failed in the first run.

## The one invoice that was not processed

`W-0258`, a valid invoice, stayed `QUEUED` until the harness gave up after 120 s. It counts as a
miss above and was not retried.

The upload endpoint queues the Celery task **before** it commits the database rows
(`upload_document` in `apps/api/src/prism_api/routers/documents.py`). Here the worker ran the task
13 ms after the job was created, did not find the row, returned `missing_job` and dropped the
task. The task result in Redis records that. The document then waits forever, and nothing reports
an error. The same code is in the first run's version and is **not fixed here**.

## Limits and hardware

As in the [first run](../e2e_500/README.md): synthetic one-page digital invoices, two layouts the
extractors were developed against, exact supplier and SKU matches in Odoo, one worker, same
machine. The 500 took 671 s, 120 s of it waiting for the lost invoice.

## The fixes

- Quantities are read as printed. The rule that restores a lost decimal point now applies only to
  amounts. All 1,268 documents in the other benchmark cohorts extract exactly as before.
  Amounts printed without decimals (`$250`) are still read as cents in the pipe layout; this run
  does not exercise that.
- When an invoice's tax is exactly the tax rounded once on the subtotal and Odoo's per-line figure
  differs, the draft bill is created with that one tax amount corrected, in the same call. The
  exact-match check is unchanged, and so are Odoo's company settings. It applies only when the bill
  has one tax; with several, it is still refused.

Raw results: `ledger.jsonl`, `summary.json`, `truth.json`, `pdf_hashes.json`, `FROZEN.sha256`.
The PDFs rebuild byte for byte with
`python experiments/e2e500/generate_after_fix.py <cohort> 472913 400 20 W`.
