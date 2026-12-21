# PRISM — project status

**Last updated:** 2026-12-21  
**Phase:** **Published** — public GitHub repo + GitHub Pages showcase live

---

## Publication

| Item | Value |
|------|--------|
| GitHub repository | https://github.com/Ibrahem-Ali-99/PRISM |
| Latest release commit | `c2b4f26` (Pages path); base-path client fix pending push |
| Initial release commit | `3733ceb91aec4b8b63d0dc138663bde88561c955` |
| Showcase (GitHub Pages) | https://ibrahem-ali-99.github.io/PRISM/portfolio/ |
| Application entry (recorded workspace) | https://ibrahem-ali-99.github.io/PRISM/overview/ |
| Pages workflow | `.github/workflows/showcase-pages.yml` |

> **Note:** After the Pages artifact path fix (`out/PRISM` upload), redeploy once; canonical URLs are **single** `/PRISM/` prefix (not `/PRISM/PRISM/`).

---

## Release verification (2026-12-21)

| Check | Result |
|-------|--------|
| Pytest API + workers + intelligence | **40 passed** (`apps/api/tests`, `apps/workers/tests`, `apps/intelligence/tests`) |
| ESLint `apps/web/src` | **0 errors**, 0 warnings |
| TypeScript `tsc --noEmit` | **Pass** |
| `npm run build:showcase` | **Pass** (51 static routes, base `/PRISM`) |
| Showcase document previews | **Pass** — `public/showcase/previews/*` + `useDocumentPreview` |
| Field highlight metadata (demo) | **Pass** — `source.page` / `bbox` on matched-ready invoice in snapshot |
| Secret scan (pre-commit) | **Pass** — `.env`, `storage/`, `node_modules/`, `experiments/output/` excluded; only `.env.example` staged |

---

## Showcase features (static)

- Recorded fixtures: `apps/web/public/showcase/fixtures/snapshot.json`
- Synthetic PDF/scan previews: `apps/web/public/showcase/previews/`
- Sync script: `scripts/sync_showcase_preview_assets.py`
- **Read-only** mutations → `showcase_read_only` (403)
- No live API or ERP required after build

---

## Portfolio screenshots

```
docs/evidence/portfolio-screenshots/01-overview.png … 08-evaluation-lab.png
```

Hosted acceptance capture (local static serve):  
`C:\Users\pc\AppData\Roaming\Cursor\browser-screenshots\page-2026-12-21T14-48-14-311Z.png`

---

## Verified benchmark claims (public summaries)

Sources: `apps/web/public/benchmarks/phase5d_*.json` (full eval JSON remains local/gitignored under `experiments/output/`).

| Claim | Value |
|-------|-------|
| Incorrect automatic readiness | **0** (n=297) |
| Automation coverage (all docs) | **70.4%** |
| Operationally eligible invoices | **97** |
| Eligible invoice automation | **66.0%** |
| Digital PDF critical-field F1 | **0.952** |
| Scan PNG critical-field F1 | **0.575** |

---

## Hosted acceptance (checklist)

| Area | Expected |
|------|----------|
| Navigation / sidebar | Static routes under `/PRISM/*` |
| Document previews | iframe/pdf from `/PRISM/showcase/previews/` |
| Reconciliation / integrations | Recorded JSON only; sync disabled |
| Evaluation Lab | Public benchmark JSON fallbacks |
| Localhost dependencies | **None** on Pages |
| Financial mutations | **Disabled** in showcase mode |

Re-verify after Pages redeploy: portfolio, overview, extraction-review for doc `029cbe32-a36d-46f7-a27d-e60a19d7dedc`, evaluation-lab, integrations.

---

## Repository hygiene

| Excluded (`.gitignore`) | Included |
|-------------------------|----------|
| `.env`, `storage/`, `experiments/output/` | Docs, scripts, synthetic benchmarks, showcase fixtures |
| `apps/web/.showcase*` build dirs | Portfolio screenshots, preview assets |

---

## Remaining limitations

- Recorded showcase only on GitHub Pages (not multi-tenant SaaS).
- Scan line automation bounded (Phase 5D); production scan-only AP not claimed.
- Live stack requires local Docker; dev credentials documented for localhost only.
- IBM Plex webfonts removed for offline/Pages build reliability (system UI fonts).

---

## Upwork portfolio

**Title:** PRISM — AI Document Intelligence & Governed ERP Automation for Industrial Procurement