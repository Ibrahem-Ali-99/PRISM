"""Publish the uploaded sample PDFs as the static preview's document previews.

    python scripts/sync_showcase_preview_assets.py <dir made by build_showcase_cases.py>
"""

from __future__ import annotations

import hashlib
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "apps" / "web" / "public" / "showcase" / "fixtures"
SNAPSHOT = FIXTURES / "snapshot.json"
OUT = ROOT / "apps" / "web" / "public" / "showcase" / "previews"


def main(cohort: Path) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for old in OUT.iterdir():
        if old.suffix in {".pdf", ".png"}:
            old.unlink()

    files = {hashlib.sha256(p.read_bytes()).hexdigest(): p for p in (cohort / "pdfs").glob("*.pdf")}
    documents = json.loads(SNAPSHOT.read_text(encoding="utf-8"))["responses"]["GET /api/v1/documents"]["body"]["items"]
    manifest = {}
    for item in documents:
        name = f"{item['id']}.pdf"
        shutil.copyfile(files[item["content_sha256"]], OUT / name)
        manifest[item["id"]] = name
    first = manifest[documents[-1]["id"]]
    manifest |= {"__default_pdf": first, "__default_image": first}
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps({"previews_dir": str(OUT), "documents": len(documents)}, indent=2))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
