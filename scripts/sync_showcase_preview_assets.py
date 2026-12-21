"""Copy sanitized synthetic preview files for static GitHub Pages showcase."""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "apps" / "web" / "public" / "showcase" / "previews"
SNAPSHOT = ROOT / "apps" / "web" / "public" / "showcase" / "fixtures" / "snapshot.json"
SAMPLE_PDF = ROOT / "benchmarks" / "samples" / "synthetic_invoice_text.pdf"
SAMPLE_SCAN = ROOT / "benchmarks" / "samples" / "synthetic_invoice_scan.png"

FIELD_SOURCES = {
    "vendor": {"page": 1, "bbox": {"x0": 56, "y0": 98, "x1": 340, "y1": 118}},
    "invoice_number": {"page": 1, "bbox": {"x0": 56, "y0": 118, "x1": 280, "y1": 138}},
    "document_date": {"page": 1, "bbox": {"x0": 56, "y0": 138, "x1": 220, "y1": 158}},
    "subtotal": {"page": 1, "bbox": {"x0": 360, "y0": 220, "x1": 480, "y1": 240}},
    "tax": {"page": 1, "bbox": {"x0": 360, "y0": 240, "x1": 480, "y1": 260}},
    "total_due": {"page": 1, "bbox": {"x0": 360, "y0": 260, "x1": 480, "y1": 280}},
}

SYNTHETIC_FILE_MAP = {
    "invoice_matched_ready": "invoice_matched_ready.pdf",
    "invoice_price_variance": "invoice_price_variance.pdf",
    "scan_review_required": "scan_review_required.png",
    "duplicate_blocked": "duplicate_blocked.pdf",
}


def _slug(filename: str) -> str:
    base = re.sub(r"^\[SYNTHETIC DEMO\]\s*", "", filename, flags=re.I).strip()
    return base.replace(" ", "_").lower()


def main() -> None:
    if not SAMPLE_PDF.is_file():
        raise SystemExit(f"Missing sample PDF: {SAMPLE_PDF}")
    OUT.mkdir(parents=True, exist_ok=True)

    shutil.copyfile(SAMPLE_PDF, OUT / "default_invoice.pdf")
    shutil.copyfile(SAMPLE_PDF, OUT / "invoice_matched_ready.pdf")
    shutil.copyfile(SAMPLE_PDF, OUT / "invoice_price_variance.pdf")
    shutil.copyfile(SAMPLE_PDF, OUT / "duplicate_blocked.pdf")
    if SAMPLE_SCAN.is_file():
        shutil.copyfile(SAMPLE_SCAN, OUT / "scan_review_required.png")
        shutil.copyfile(SAMPLE_SCAN, OUT / "default_scan.png")
    else:
        shutil.copyfile(SAMPLE_PDF, OUT / "scan_review_required.png")

    snap = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    items = snap.get("responses", {}).get("GET /api/v1/documents", {}).get("body", {}).get("items", [])
    manifest: dict[str, str] = {
        "__default_pdf": "default_invoice.pdf",
        "__default_image": "default_scan.png" if SAMPLE_SCAN.is_file() else "invoice_matched_ready.pdf",
    }

    for item in items:
        did = item.get("id")
        fn = item.get("filename") or ""
        if not did:
            continue
        for key, dest in SYNTHETIC_FILE_MAP.items():
            if key in fn.lower():
                manifest[did] = dest
                manifest[fn] = dest
                break
        else:
            ct = item.get("content_type") or ""
            if "pdf" in ct:
                manifest.setdefault(did, "default_invoice.pdf")
            elif ct.startswith("image/"):
                manifest.setdefault(did, manifest["__default_image"])

    matched_ready_id = None
    for item in items:
        if "invoice_matched_ready" in (item.get("filename") or ""):
            matched_ready_id = item["id"]
            break

    if matched_ready_id:
        doc_key = f"GET /api/v1/documents/{matched_ready_id}"
        entry = snap.get("responses", {}).get(doc_key)
        if entry and isinstance(entry.get("body"), dict):
            payload = entry["body"].setdefault("review_payload", {})
            fields = payload.setdefault("fields", {})
            for name, source in FIELD_SOURCES.items():
                if name in fields and isinstance(fields[name], dict):
                    fields[name]["source"] = source

    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    SNAPSHOT.write_text(json.dumps(snap, indent=2), encoding="utf-8")
    print(json.dumps({"previews_dir": str(OUT), "manifest_entries": len(manifest)}, indent=2))


if __name__ == "__main__":
    main()