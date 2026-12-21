"""Capture eight 1000×750 portfolio PNGs (requires API :8000, Next :3000, playwright chromium)."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "evidence" / "portfolio-screenshots"
WEB = os.environ.get("CAPTURE_BASE_URL", "http://localhost:3000")
API = os.environ.get("CAPTURE_API_URL", "http://127.0.0.1:8000")

ROUTES: list[tuple[str, str | None]] = [
    ("01-overview.png", "/overview"),
    ("02-documents.png", "/documents"),
    ("03-extraction-review.png", None),
    ("04-entity-matching.png", None),
    ("05-reconciliation.png", "/reconciliation"),
    ("06-exceptions.png", "/exceptions"),
    ("07-integrations.png", "/integrations"),
    ("08-evaluation-lab.png", "/evaluation-lab"),
]


def login() -> str:
    r = httpx.post(
        f"{API}/api/v1/auth/login",
        json={"email": "admin@prism-demo.example.com", "password": "ChangeMe123!"},
        timeout=30.0,
    )
    r.raise_for_status()
    return r.json()["access_token"]


def demo_doc_id(tok: str) -> str:
    r = httpx.get(
        f"{API}/api/v1/documents",
        headers={"Authorization": f"Bearer {tok}"},
        timeout=30.0,
    )
    r.raise_for_status()
    items = r.json().get("items", [])
    for row in items:
        if "invoice_matched_ready" in row.get("filename", ""):
            return row["id"]
    if not items:
        raise RuntimeError("No documents in API — run scripts/seed_phase6_demo.py first.")
    return items[0]["id"]


def main() -> None:
    from playwright.sync_api import sync_playwright

    tok = login()
    doc = demo_doc_id(tok)
    ROUTES[2] = ("03-extraction-review.png", f"/extraction-review/{doc}")
    ROUTES[3] = ("04-entity-matching.png", f"/extraction-review/{doc}?panel=matching")
    OUT.mkdir(parents=True, exist_ok=True)
    for old in OUT.glob("*.png"):
        old.unlink()
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge")
        ctx = browser.new_context(viewport={"width": 1000, "height": 750})
        ctx.add_init_script(f'window.localStorage.setItem("prism_token", {json.dumps(tok)});')
        page = ctx.new_page()
        for fname, route in ROUTES:
            assert route
            page.goto(f"{WEB}{route}", wait_until="networkidle", timeout=90000)
            page.wait_for_selector("h1", timeout=45000)
            page.wait_for_timeout(1500)
            dest = OUT / fname
            page.screenshot(path=str(dest), full_page=False)
            print("wrote", dest)
        browser.close()


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # noqa: BLE001
        print(exc, file=sys.stderr)
        raise SystemExit(1) from exc