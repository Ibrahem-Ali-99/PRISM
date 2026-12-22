# PRISM — project status

**Release:** corrective release for reconciliation safety. Development is stopped after this release.

**Recommended use:** a template-specific digital-PDF demonstration with human review. PRISM is **not** ready as
general invoice automation: extraction does not generalize to unseen layouts.

## What this release changes

- Missing, partial or misread invoice lines block reconciliation, and ERP sync re-checks stored invoices.
- A unit price that differs from the purchase order is never "ready without correction". A person may still approve it.
- Previously published benchmark figures are replaced. See [docs/BENCHMARK_REPORT.md](docs/BENCHMARK_REPORT.md).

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
- Bills created by the previous release are not re-checked; review them in the ERP.
- The hosted demo is a recording made before the reconciliation fixes, and it is labelled as such.
