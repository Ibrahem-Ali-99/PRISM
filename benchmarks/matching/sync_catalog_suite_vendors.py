"""Catalog sync: one exclusive suite vendor alias per supplier id (no cross-supplier alias collisions)."""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SUITE = json.loads((ROOT / "benchmarks" / "suite" / "manifest.json").read_text(encoding="utf-8"))
MANIFEST_PATH = Path(__file__).resolve().parent / "manifest.json"


def main() -> None:
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    suppliers_by_id = {s["id"]: s for s in manifest["catalog"]["suppliers"]}
    alias_owner: dict[str, str] = {}
    added = 0
    for doc in SUITE["documents"]:
        fam = doc.get("layout_family", "")
        m = re.search(r"family_(\d+)", fam)
        if not m:
            continue
        sup_id = f"sup_{int(m.group(1)):03d}"
        vendor = doc.get("ground_truth", {}).get("vendor")
        if not vendor or sup_id not in suppliers_by_id:
            continue
        if vendor in alias_owner and alias_owner[vendor] != sup_id:
            continue
        alias_owner[vendor] = sup_id
        aliases = suppliers_by_id[sup_id].setdefault("aliases", [])
        if vendor not in aliases:
            aliases.append(vendor)
            added += 1
    # Remove suite vendor aliases from wrong suppliers when re-syncing
    suite_vendors = set(alias_owner.keys())
    for sup in suppliers_by_id.values():
        sup["aliases"] = [a for a in sup.get("aliases", []) if a not in suite_vendors or alias_owner.get(a) == sup["id"]]
        if alias_owner.get(sup["id"]):
            pass
        for v, owner in alias_owner.items():
            if owner == sup["id"] and v not in sup["aliases"]:
                sup["aliases"].append(v)
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps({"aliases_added": added, "unique_vendors": len(alias_owner)}, indent=2))


if __name__ == "__main__":
    main()