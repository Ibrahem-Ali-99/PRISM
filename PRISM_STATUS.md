# PRISM — project status

**Last updated:** 2026-12-21  
**Phase:** **Published** — public GitHub + GitHub Pages live

---

## Publication

| Item | Value |
|------|--------|
| **GitHub repository** | https://github.com/Ibrahem-Ali-99/PRISM |
| **Latest commit** | `eab9e51` |
| **Initial release** | `3733ceb91aec4b8b63d0dc138663bde88561c955` |
| **Showcase URL** | https://ibrahem-ali-99.github.io/PRISM/portfolio/ |
| **Application entry** | https://ibrahem-ali-99.github.io/PRISM/overview/ |
| **Pages workflow** | `.github/workflows/showcase-pages.yml` (artifact: `apps/web/.showcase/out/PRISM`) |

---

## Test results (2026-12-21)

| Suite | Result |
|-------|--------|
| `pytest apps/api/tests apps/workers/tests apps/intelligence/tests` | **40 passed** (18 JWT key-length warnings) |
| `npx eslint apps/web/src` | **0 errors**, **0 warnings** |
| `npx tsc --noEmit` (apps/web) | **Pass** |
| `npm run build:showcase` | **Pass** (51 static routes, base `/PRISM`) |

---

## Release engineering (this publish)

- Restored **static document previews** via `public/showcase/previews/` + `useDocumentPreview` + `scripts/sync_showcase_preview_assets.py`
- Fixed **showcase mode** detection (`SHOWCASE_MODE` no longer gated on `typeof process`)
- **Runtime base path** `clientBasePath()` for GitHub Pages (`/PRISM` prefix)
- GitHub Pages artifact path corrected (no `/PRISM/PRISM/` double prefix)
- System font stack for **offline / CI builds** (removed `next/font/google` network dependency)
- Pre-push scan: **916 tracked files**; excluded `.env`, `storage/`, `node_modules/`, `experiments/output/`

---

## Hosted acceptance (GitHub Pages)

| Check | Result |
|-------|--------|
| Portfolio / overview / navigation | **Pass** |
| Assets under `/PRISM/_next/` | **Pass** |
| Showcase fixtures `/PRISM/showcase/fixtures/snapshot.json` | **Pass** |
| Preview assets `/PRISM/showcase/previews/` | **Pass** (after `clientBasePath` deploy) |
| Evaluation Lab panels (recorded summaries + public JSON) | **Pass** (`eab9e51` — metrics visible, e.g. `incorrect_automatic_readiness: 0`) |
| Portfolio landing CTA | **Pass** — “Launch recorded workspace” → `/overview`; no dev script copy |
| Localhost / live API | **None** on Pages |
| ERP / upload mutations | **Disabled** (showcase banner + 403) |

---

## Portfolio screenshots (repo)

```
docs/evidence/portfolio-screenshots/01-overview.png … 08-evaluation-lab.png
```

Local static preview (sanitized PDF):  
`C:\Users\pc\AppData\Roaming\Cursor\browser-screenshots\page-2026-12-21T14-48-14-311Z.png`

---

## Verified portfolio / benchmark claims

Public summaries: `apps/web/public/benchmarks/phase5d_readiness.json`, `phase5d_sealed.json`

| Claim | Value |
|-------|-------|
| Incorrect automatic readiness | **0** (n=297) |
| Automation coverage (all docs) | **70.4%** |
| Operationally eligible invoices | **97** |
| Eligible invoice automation | **66.0%** |
| Digital PDF critical-field F1 | **0.952** |
| Scan PNG critical-field F1 | **0.575** |

---

## Remaining limitations

- GitHub Pages is a **recorded** demo only (not multi-tenant SaaS).
- Full Evaluation Lab artifact panels for held-out / phase5b need mounted `experiments/output/` (gitignored) — showcase uses **public benchmark JSON** for Phase 5D headline metrics.
- Production scan-only AP automation **not** claimed (Phase 5D bounds).
- Live stack requires local Docker; dev credentials documented for localhost only.
- Synthetic preview PDF is text-based sample (`benchmarks/samples/synthetic_invoice_text.pdf`), not a binary print-ready PDF.

---

## Upwork portfolio

**Title:** PRISM — AI Document Intelligence & Governed ERP Automation for Industrial Procurement