# Second 500-invoice run, after the fixes: frozen plan

Written and committed before any of the 500 invoices was processed. **This run was made after
fixing the two defects the [first run](../e2e_500/README.md) found**, so it shows that those fixes
work on new data; it is not a blind test of unknown defects.

- Product code: commit `2a203dd` (main at `ea363a0` plus the two fixes).
- New seed **472913**, tag `W`, 30 new supplier names (`experiments/e2e500/generate_after_fix.py`).
- Same generator, layouts, planted errors, path, definitions and scoring as the first
  [plan](../e2e_500/PLAN.md); `generate.py`, `seed_odoo.py`, `run.py` and `score.py` are unchanged.
- New PostgreSQL, Redis and Odoo 18 databases in disposable containers. Odoo keeps its default
  per-line tax rounding.
- Scored once. No second seed and no retry of a failed invoice.

Smoke test (seed 2222, 10 invoices, separate databases): ran end to end; nothing needed fixing.
