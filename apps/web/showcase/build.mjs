/**
 * Static export for GitHub Pages — recorded showcase only (no API rewrites).
 * Usage: node showcase/build.mjs
 * Output: apps/web/.showcase/out  (serve at /PRISM/)
 */
import { spawnSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const appDir = path.resolve(here, "..");
let work = path.join(appDir, ".showcase");
const basePath = (process.env.SHOWCASE_BASE_PATH ?? "/PRISM").replace(/\/$/, "");

const fixturesSrc = path.join(appDir, "public", "showcase", "fixtures");
if (!fs.existsSync(path.join(fixturesSrc, "snapshot.json"))) {
  console.error("Missing public/showcase/fixtures/snapshot.json — run scripts/record_showcase_snapshot.py");
  process.exit(1);
}

try {
  fs.rmSync(work, { recursive: true, force: true, maxRetries: 3, retryDelay: 200 });
} catch (err) {
  const fallback = path.join(appDir, ".showcase-build");
  if (work === fallback) throw err;
  console.warn("Could not clear .showcase; using .showcase-build instead:", err?.message ?? err);
  work = fallback;
  fs.rmSync(work, { recursive: true, force: true, maxRetries: 3, retryDelay: 200 });
}
fs.mkdirSync(work, { recursive: true });

for (const item of [
  "package.json",
  "package-lock.json",
  "tsconfig.json",
  "postcss.config.mjs",
  "next-env.d.ts",
  "eslint.config.mjs",
  "public",
  "src",
  "showcase",
]) {
  const from = path.join(appDir, item);
  if (fs.existsSync(from)) {
    fs.cpSync(from, path.join(work, item), { recursive: true });
  }
}

const nextConfig = `import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  output: "export",
  basePath: "${basePath}",
  assetPrefix: "${basePath}/",
  trailingSlash: true,
  images: { unoptimized: true },
  poweredByHeader: false,
  env: {
    NEXT_PUBLIC_SHOWCASE_MODE: "1",
    NEXT_PUBLIC_SHOWCASE_BASE_PATH: "${basePath}",
    NEXT_PUBLIC_BASE_PATH: "${basePath}",
  },
};

export default nextConfig;
`;
fs.writeFileSync(path.join(work, "next.config.ts"), nextConfig);

if (!fs.existsSync(path.join(work, "node_modules"))) {
  fs.symlinkSync(path.join(appDir, "node_modules"), path.join(work, "node_modules"), "junction");
}

console.log("Building static showcase in", work);
const build = spawnSync("npm", ["run", "build"], {
  cwd: work,
  stdio: "inherit",
  shell: true,
  env: { ...process.env, NEXT_PUBLIC_SHOWCASE_MODE: "1", NEXT_PUBLIC_SHOWCASE_BASE_PATH: basePath },
});
if (build.status !== 0) process.exit(build.status ?? 1);

const out = path.join(work, "out");
const segment = basePath.replace(/^\//, "");
if (segment) {
  const nested = path.join(out, segment);
  fs.mkdirSync(nested, { recursive: true });
  for (const name of fs.readdirSync(out)) {
    if (name === segment) continue;
    fs.renameSync(path.join(out, name), path.join(nested, name));
  }
  fs.writeFileSync(path.join(out, ".nojekyll"), "");
  fs.writeFileSync(path.join(nested, ".nojekyll"), "");
}

const previewUrl = `http://127.0.0.1:4173${basePath}/portfolio/`;
console.log(
  JSON.stringify({
    ok: true,
    out,
    basePath,
    preview: previewUrl,
    serve: `npx serve ${out} -l 4173`,
  }),
);