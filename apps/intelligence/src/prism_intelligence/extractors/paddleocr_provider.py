"""Optional PaddleOCR provider — imported only when installed."""

from __future__ import annotations

import time
from pathlib import Path

from PIL import Image


def paddle_available() -> bool:
    try:
        import paddleocr  # noqa: F401

        return True
    except Exception:
        return False


def ocr_image_to_text(path: Path) -> tuple[str, float]:
    started = time.perf_counter()
    from paddleocr import PaddleOCR

    engine = PaddleOCR(use_angle_cls=True, lang="en", show_log=False)
    result = engine.ocr(str(path), cls=True)
    lines: list[str] = []
    for block in result or []:
        for line in block or []:
            if line and len(line) > 1:
                lines.append(str(line[1][0]))
    text = "\n".join(lines)
    return text, (time.perf_counter() - started) * 1000


def pdf_first_page_to_image(path: Path) -> Image.Image:
    import pdfplumber

    with pdfplumber.open(path) as pdf:
        page = pdf.pages[0]
        return page.to_image(resolution=200).original