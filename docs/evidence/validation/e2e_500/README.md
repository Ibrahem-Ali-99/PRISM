# PRISM end-to-end run on 500 synthetic invoices (2026-12-23)

500 new digital PDF invoices (400 valid, 100 with one planted error each) went through the real
path: upload, extraction, matching, reconciliation, approval by a second user, authorization,
Odoo 18 draft bill, read back. Product code is `origin/main` at `2067132`, unchanged. The
[plan](PLAN.md) and answers were committed before processing and the set was scored once.

## Results

| Measure | Result |
|---|---|
| Key fields read correctly (8 per invoice) | **4000 / 4000** |
| Line item cells read correctly (SKU, quantity, price, total) | **10060 / 10112** (99.49%) |
| Invoices with every field and line correct | **450 / 500** |
| Planted errors caught: wrong price | **20 / 20** |
| Planted errors caught: wrong quantity | **20 / 20** |
| Planted errors caught: wrong total | **20 / 20** |
| Planted errors caught: duplicate invoice | **20 / 20** |
| Planted errors caught: billed more than received | **20 / 20** |
| Invalid invoices wrongly cleared | **0 / 100** |
| Valid invoices cleared with no correction | **361 / 400** (90.25%) |
| Cleared invoices that got an Odoo draft bill | **243 / 361** (118 refused) |
| Draft bills matching the approved invoice to the cent | **243 / 243** |
| Total value of those bills | **USD 4,085,863.68** |
| Valid invoices that ended as a correct draft bill, untouched | **243 / 400** (60.75%) |
| Upload to reconciliation result, median / p95 (n=500) | **0.163 s / 0.181 s** |
| Upload to draft bill, median / p95 (n=243) | **1.23 s / 1.43 s** |

A separate read of Odoo found 243 vendor bills, all draft, summing to the same total. None
belongs to an invoice with a planted error.

## Why 157 valid invoices did not end as a bill

**39 stopped before approval: large quantities are misread in the pipe table.** All 52 wrong
cells are quantities of 100 or more in the `Description | SKU | Qty | Unit | Amount` layout, read
at one hundredth of their value (`223` became `2.23`). `_parse_money` in
`apps/intelligence/src/prism_intelligence/extractors/deterministic.py` treats a number of three
or more digits without a decimal point as cents, and the pipe rule passes it quantities.
Numbered layout: 200 / 200 valid cleared. Pipe layout: 161 / 200. Every misread invoice was
blocked; none was approved with a wrong quantity. The familiar-layout sets in this repository do
not appear to exercise this: the one generator checked uses quantities of 1 to 8.

**118 stopped at the Odoo write: tax differs by rounding.** These invoices compute tax once on
the subtotal. Odoo's default rounds tax on each line and then adds. Where the two differ, PRISM
refuses to write the bill. This explains all 118: every refused invoice differs between the two
methods and every billed one agrees. They are worth USD 2,447,692.07 and stay `pending`. The
message tells the user to correct the taxes on the order, which would not fix a rounding
difference. By the code's arithmetic, Odoo's "round globally" company setting would let the check
pass; that was not tested. How often this happens with real suppliers depends on how each one
rounds; these synthetic invoices all round once.

## Reading the planted-error numbers

- All 100 were not cleared, and each raised an exception naming its kind of error.
- 11 of them (5 wrong quantity, 3 billed over received, 2 wrong price, 1 wrong total) also had
  the quantity misread above, so they would have been stopped anyway. **89** were caught on a
  correctly read document.
- 18 of the 20 wrong prices could still be submitted and approved by a reviewer. A price
  difference is a warning a person may accept, by design. The other 80 planted errors were
  blocked. What happens after someone accepts a price variance was not tested.

## Limits of this run

- Synthetic, digital, one page, US dollars, one tax rate per invoice.
- Two layouts the extractors were developed against. Not tested: the tab and compact layouts,
  unseen layouts, scans. These results say nothing about them.
- Suppliers and products exist in Odoo with exactly the names and SKUs printed on the invoices,
  so matching was as easy as it gets.
- No freight, discounts, credit notes, partial prior billing or other currencies.
- One invoice at a time with one worker; this is not a load test. The 500 took 507 s.
- The purchase sync reads at most 500 orders and 500 receipts, without paging. This run used 480.

## Hardware

AMD Ryzen 7 9800X3D (8 cores, 16 threads), 31.1 GB RAM, Windows 11, no GPU used. API and one
Celery worker (`--pool=solo`) ran on the host. PostgreSQL 16, Redis 7 and Odoo 18.0-20261215 ran
in temporary Docker containers (6 CPUs, 13.6 GB). Other unrelated containers were running.

## Raw results and reproduction

| File | Content |
|---|---|
| `PLAN.md` | plan and definitions, frozen before processing |
| `truth.json` | correct answers, suppliers, processing order |
| `pdf_hashes.json` | SHA-256 of the 500 PDFs |
| `FROZEN.sha256` | SHA-256 of the harness, plan, answers and hash list |
| `ledger.jsonl` | one row per invoice: what was read, decided and written |
| `summary.json` | output of `score.py`. Its `seconds_upload_to_bill` covers all 361 approved invoices, refused ones included; the table above uses the 243 with a bill |

The PDFs are not committed. The same seed rebuilds them byte for byte (checked):

```bash
python experiments/e2e500/generate.py <cohort> 830517 400 20 V
python experiments/e2e500/seed_odoo.py <cohort>   # temporary Odoo 18 on port 8599 only
python experiments/e2e500/run.py <cohort> <cohort>/ledger.jsonl
python experiments/e2e500/score.py <cohort> <cohort>/ledger.jsonl <summary.json>
```
