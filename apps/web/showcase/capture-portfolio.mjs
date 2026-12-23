/**
 * Capture eight 1000×750 portfolio screenshots (live API + Next.js on :3000).
 * Uses API login token — login form never appears in captures.
 * With CAPTURE_SHOWCASE=1 it captures the static preview instead (no API), e.g.
 * CAPTURE_BASE_URL=http://127.0.0.1:4173/PRISM
 */
import { mkdir, readdir, unlink } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
const repoRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../..");
const outDir = path.join(repoRoot, "docs/evidence/portfolio-screenshots");
const WEB = process.env.CAPTURE_BASE_URL ?? "http://localhost:3000";
const API = process.env.CAPTURE_API_URL ?? "http://127.0.0.1:8000";
const SHOWCASE = process.env.CAPTURE_SHOWCASE === "1";
// CBC-10482 in the preview snapshot: matched, approved and sent to Odoo.
const SHOWCASE_DOC = "2d593df7-7950-493b-81c7-15c6b8f2ea50";

const ROUTES = [
  { file: "01-overview.png", path: "/overview" },
  { file: "02-documents.png", path: "/documents" },
  { file: "03-extraction-review.png", path: null },
  { file: "04-entity-matching.png", path: null },
  { file: "05-reconciliation.png", path: "/reconciliation" },
  { file: "06-exceptions.png", path: "/exceptions" },
  { file: "07-integrations.png", path: "/integrations" },
  { file: "08-evaluation-lab.png", path: "/evaluation-lab" },
];

async function liveDocId(token) {
  const res = await fetch(`${API}/api/v1/documents`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!res.ok) throw new Error(`List documents failed: ${res.status}`);
  const items = (await res.json()).items ?? [];
  const hit =
    items.find((d) => String(d.filename || "").includes("invoice_matched_ready")) ?? items[0];
  if (!hit) throw new Error("No documents in API — run scripts/seed_phase6_demo.py");
  return hit.id;
}

async function fetchToken() {
  const res = await fetch(`${API}/api/v1/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      email: "admin@prism-demo.example.com",
      password: "ChangeMe123!",
    }),
  });
  if (!res.ok) throw new Error(`API login failed: ${res.status}`);
  return res.json().then((j) => j.access_token);
}

async function cleanOutDir() {
  await mkdir(outDir, { recursive: true });
  for (const name of await readdir(outDir)) {
    if (name.endsWith(".png")) await unlink(path.join(outDir, name));
  }
}

async function main() {
  const token = SHOWCASE ? null : await fetchToken();
  const docId = SHOWCASE ? SHOWCASE_DOC : await liveDocId(token);
  ROUTES[2].path = `/extraction-review/${docId}`;
  ROUTES[3].path = `/extraction-review/${docId}?panel=matching`;

  const { chromium } = await import("playwright");
  await cleanOutDir();
  const browser = await chromium.launch({ channel: "msedge" });
  const context = await browser.newContext({
    // A desktop layout, scaled down to the 1000×750 output.
    viewport: { width: 1280, height: 960 },
    deviceScaleFactor: 1000 / 1280,
  });
  if (token) await context.addInitScript((t) => {
    window.localStorage.setItem("prism_token", t);
  }, token);
  const page = await context.newPage();

  for (const r of ROUTES) {
    await page.goto(`${WEB}${r.path}`, { waitUntil: "networkidle", timeout: 90000 });
    await page.waitForSelector("h1", { timeout: 45000 });
    await page.waitForTimeout(1500);
    // The review panels sit below the document at this width; bring the captured one into view.
    if (r.file === "04-entity-matching.png") {
      await page.getByRole("tab", { name: "Entity match" }).evaluate((b) => b.scrollIntoView());
    }
    await page.addStyleTag({ content: "nextjs-portal { display: none !important; }" });
    const shot = path.join(outDir, r.file);
    await page.screenshot({ path: shot, fullPage: false });
    console.log("wrote", shot, page.url());
  }
  await browser.close();
}

main().catch((e) => {
  console.error(e);
  process.exit(1);
});