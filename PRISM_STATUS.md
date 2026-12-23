# PRISM — project status

**Release:** corrective release for reconciliation safety, followed by ERP sync fixes (PRs #4, #5 and #6). Development
is stopped.

**Recommended use:** a template-specific digital-PDF demonstration with human review. PRISM is **not** ready as
general invoice automation: extraction does not generalize to unseen layouts.

## What this release changes

- Missing, partial or misread invoice lines block reconciliation, and ERP sync re-checks stored invoices.
- A unit price that differs from the purchase order is never "ready without correction". A person may still approve it.
- Previously published benchmark figures are replaced. See [docs/BENCHMARK_REPORT.md](docs/BENCHMARK_REPORT.md).

## ERP sync fixes since the corrective release

- **#4:** a sync authorization covers one approval. Revoking or re-approving clears it. A write whose outcome is unknown
  is never repeated.
- **#5:** a send changes no Odoo company, partner or user record. Odoo calls time out, and a revocation that fails is
  reported instead of ignored.
- **#6:** the draft bill is built from the approved invoice lines and read back and compared. Changing a document after
  approval revokes the approval.

**What to expect when sending:**

- Approvals made before #6 must be approved again.
- Freight, or a line total that is not quantity × unit price, stops the send.
- Tax comes from the purchase order line. If it does not give the invoice's tax exactly, the send stops.

**Checked on a disposable Odoo 18:** untaxed, taxed, partial and rounded-tax bills matched their invoices exactly, and
an unmappable tax created no bill. **Not verified on a real Odoo:** global tax rounding, foreign currency, several taxes
per line, other units of measure.

## Public pages

| Page | URL |
|------|-----|
| Portfolio | https://ibrahem-ali-99.github.io/PRISM/portfolio/ |
| Evaluation Lab | https://ibrahem-ali-99.github.io/PRISM/evaluation-lab/ |
| Analytics | https://ibrahem-ali-99.github.io/PRISM/analytics/ |
| Recorded workspace | https://ibrahem-ali-99.github.io/PRISM/overview/ |

## Remaining limitations

- Extraction is template-specific. On unseen layouts no valid invoice was automated.
- Scanned documents require review. The worker image has no Tesseract.
- Nine familiar-template scans misread the vendor and go to manual review.
- Misreadings that stay arithmetically consistent can pass reconciliation.
- The review screen cannot add a line, so an invoice with no extracted lines stays blocked there.
- Bills created before #6 were not compared with their invoices; review them in the ERP.
- The hosted demo is a recording made before the reconciliation fixes, and it is labelled as such.
