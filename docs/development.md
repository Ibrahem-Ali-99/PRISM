# Development guide (Phase 1A foundation)

## Python

Use Python 3.13 via the Windows launcher:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -U pip
pip install -e "./apps/api[dev]" -e "./apps/workers[dev]"
pip install -r experiments/requirements.txt
```

## Node

```powershell
npm install
npm run dev:web
```

## Lint & test

```powershell
pip install ruff pytest
ruff check apps experiments tests
pytest
npm run lint:web
```

## Experiments

```powershell
python experiments/run_phase1a_extraction.py
python experiments/run_phase1a_erp_odoo.py
```

Outputs are written under `experiments/output/` (gitignored).