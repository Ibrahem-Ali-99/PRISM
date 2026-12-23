"""The second run's cohort: generate.py unchanged, with 30 other supplier names.

Usage: python generate_after_fix.py <out_dir> <seed> <valid> <per_defect> <tag>
"""

from __future__ import annotations

import random
import sys
from pathlib import Path

import generate

generate.SUPPLIER_STEMS = [
    "Aldergrove", "Birchcombe", "Calloway", "Deverell", "Elmstead", "Foxcroft", "Grantchester", "Hollins",
    "Ingleby", "Juniper Fold", "Kestrel Lane", "Lanthorne", "Mossgiel", "Netherby", "Orchardson", "Penhallow",
    "Quarrendon", "Rosthwaite", "Silverdale Cross", "Tamworth Gill", "Underhay", "Varley", "Windlass", "Yeadon",
    "Ashcombe", "Blythewood", "Cotterill", "Dovestone", "Everingham", "Fernleigh",
]
_build_suppliers = generate.build_suppliers


def build_suppliers(rng: random.Random, tag: str, count: int) -> list[dict]:
    suppliers = _build_suppliers(rng, tag, count)
    for supplier in suppliers:  # no tag suffix on the printed name
        supplier["name"] = supplier["name"].removesuffix(f" {tag}")
    return suppliers


generate.build_suppliers = build_suppliers

if __name__ == "__main__":
    generate.main(Path(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]), sys.argv[5])
