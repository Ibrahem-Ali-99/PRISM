# Public preview

The GitHub Pages site is a static export that replays a snapshot of one workspace. Writes are turned off.

## Rebuild the snapshot

Use disposable services only: an empty PostgreSQL database, Redis, the API on port 8597, one worker and an Odoo 18
on port 8599 with `purchase_stock` and `account`. Set `PRISM_ODOO_URL` and `PRISM_ODOO_DB` to that Odoo.

```powershell
.\.venv\Scripts\python.exe scripts\build_showcase_cases.py make <dir>
.\.venv\Scripts\python.exe experiments\e2e500\seed_odoo.py <dir>
.\.venv\Scripts\python.exe scripts\build_showcase_cases.py run <dir>
.\.venv\Scripts\python.exe scripts\record_showcase_snapshot.py
.\.venv\Scripts\python.exe scripts\sync_showcase_preview_assets.py <dir>
```

The cases are matched, price difference, short delivery, wrong total, duplicate, awaiting approval, approved and sent
to Odoo. `run` stops if the pipeline disagrees with a case's expected result; never edit the snapshot's values by hand.

## Static export (GitHub Pages)

```powershell
cd D:\Prism\apps\web
npm run build:showcase
npx serve .showcase/out -l 4173
```

Open **http://127.0.0.1:4173/PRISM/** (assets are nested under `/PRISM/` in `out/`).

## Run the preview in development

```powershell
cd D:\Prism\apps\web
$env:NEXT_PUBLIC_SHOWCASE_MODE="1"
npm run dev
```

## Screenshots

**Warning:** the script deletes every existing PNG in `docs/evidence/portfolio-screenshots/` before it captures. If a capture fails, the folder is left incomplete.

To capture the preview (how the committed images are made), build and serve the static export first (above), then run:

```powershell
cd D:\Prism
$env:CAPTURE_SHOWCASE="1"
$env:CAPTURE_BASE_URL="http://127.0.0.1:4173/PRISM"
node apps/web/showcase/capture-portfolio.mjs
```

| Variable | Effect |
|----------|--------|
| `CAPTURE_SHOWCASE=1` | Captures the static preview; no API or login token is used |
| `CAPTURE_BASE_URL` | Base URL to capture (default `http://localhost:3000`) |

Without `CAPTURE_SHOWCASE=1` the script captures the live workspace and needs the API and seeded data. It requires Playwright (`npm i --no-save playwright`) and Microsoft Edge.

Outputs 1000×750 PNGs under `docs/evidence/portfolio-screenshots/`.

**Public sites must not** expose credentials, unrestricted uploads, or live ERP financial writes.