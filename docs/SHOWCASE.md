# PRISM portfolio showcase

## Modes

| Mode | URL | Data |
|------|-----|------|
| **Live workspace** | http://localhost:3000/login | PostgreSQL + API + Odoo |
| **Recorded showcase** | `NEXT_PUBLIC_SHOWCASE_MODE=1` + http://localhost:3000/overview | `apps/web/public/showcase/fixtures/snapshot.json` |
| **Landing** | http://localhost:3000/portfolio | Marketing overview |

## Record fixtures

```powershell
cd D:\Prism
docker compose -f docker/compose.dev.yml up -d
$env:PYTHONPATH="apps/api/src;apps/intelligence/src;apps/workers/src"
.\.venv\Scripts\python.exe scripts\seed_dev.py
.\.venv\Scripts\python.exe scripts\seed_phase6_demo.py
.\.venv\Scripts\python.exe scripts\record_showcase_snapshot.py
.\.venv\Scripts\python.exe scripts\sync_showcase_preview_assets.py
```

## Static export (GitHub Pages)

```powershell
cd D:\Prism\apps\web
npm run build:showcase
npx serve .showcase/out -l 4173
```

Open **http://127.0.0.1:4173/PRISM/portfolio/** (assets are nested under `/PRISM/` in `out/`).

## Run showcase (dev)

```powershell
cd D:\Prism\apps\web
$env:NEXT_PUBLIC_SHOWCASE_MODE="1"
npm run dev
```

Open `/overview` — a header button marks recorded mode; writes return 403.

## Screenshots

**Warning:** the script deletes every existing PNG in `docs/evidence/portfolio-screenshots/` before it captures. If a capture fails, the folder is left incomplete.

To capture the recorded demo (how the committed images are made), build and serve the static export first (above), then run:

```powershell
cd D:\Prism
$env:CAPTURE_SHOWCASE="1"
$env:CAPTURE_BASE_URL="http://127.0.0.1:4173/PRISM"
node apps/web/showcase/capture-portfolio.mjs
```

| Variable | Effect |
|----------|--------|
| `CAPTURE_SHOWCASE=1` | Captures the recorded demo; no API or login token is used |
| `CAPTURE_BASE_URL` | Base URL to capture (default `http://localhost:3000`) |

Without `CAPTURE_SHOWCASE=1` the script captures the live workspace and needs the API and seeded data. It requires Playwright (`npm i --no-save playwright`) and Microsoft Edge.

Outputs 1000×750 PNGs under `docs/evidence/portfolio-screenshots/`.

**Public sites must not** expose credentials, unrestricted uploads, or live ERP financial writes.