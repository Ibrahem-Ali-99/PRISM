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
npm run lint:web
```

For `pytest`, use the temporary containers below.

## Tests without touching the development database

The API tests write to whatever `DATABASE_URL` points at, and the default is the development
database on port 5433. Run them against throwaway Postgres and Redis containers instead.
From the repository root, in one PowerShell window:

```powershell
docker run -d --rm --name prism-tmp-pg -e POSTGRES_USER=prism -e POSTGRES_PASSWORD=prism_tmp_test -e POSTGRES_DB=prism_test -p 127.0.0.1:5545:5432 postgres:16-alpine
docker run -d --rm --name prism-tmp-redis -p 127.0.0.1:6390:6379 redis:7-alpine
do { Start-Sleep 1; docker exec prism-tmp-pg pg_isready -h 127.0.0.1 -U prism -q } until ($LASTEXITCODE -eq 0)

$env:DATABASE_URL="postgresql+psycopg://prism:prism_tmp_test@127.0.0.1:5545/prism_test"
$env:REDIS_URL="redis://127.0.0.1:6390/0"
$env:ODOO_URL="http://127.0.0.1:1"            # unreachable on purpose
$env:STORAGE_ROOT="$env:TEMP\prism-test-storage"
$env:PYTHONPATH="apps/api/src;apps/intelligence/src;apps/workers/src"

cd apps/api; ..\..\.venv\Scripts\python.exe -m alembic upgrade head; cd ../..
.\.venv\Scripts\python.exe scripts\seed_dev.py
.\.venv\Scripts\python.exe -m pytest apps/api/tests apps/workers/tests apps/intelligence/tests -q

docker stop prism-tmp-pg prism-tmp-redis
Remove-Item Env:DATABASE_URL, Env:REDIS_URL, Env:ODOO_URL, Env:STORAGE_ROOT, Env:PYTHONPATH
```

Close the window afterwards if any step fails, so the variables do not leak into other commands.

## Experiments

```powershell
python experiments/run_phase1a_extraction.py
python experiments/run_phase1a_erp_odoo.py
```

Outputs are written under `experiments/output/` (gitignored).