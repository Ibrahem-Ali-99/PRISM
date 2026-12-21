"""CPU OCR via Tesseract (optional dependency — no torch required)."""

from __future__ import annotations

import os
import shutil
import time
from pathlib import Path

from PIL import Image

from prism_intelligence.extractors.ocr_layout import OcrToken, parse_tokens
from prism_intelligence.extractors.ocr_text_normalize import normalize_ocr_plaintext
from prism_intelligence.extractors.scan_preprocess import preprocess_for_ocr

_TESSERACT_CMD_CANDIDATES = (
    r"C:\Program Files\Tesseract-OCR\tesseract.exe",
    r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
)


def _configure_tesseract() -> None:
    import pytesseract

    if shutil.which("tesseract"):
        return
    for candidate in _TESSERACT_CMD_CANDIDATES:
        if Path(candidate).is_file():
            pytesseract.pytesseract.tesseract_cmd = candidate
            os.environ["PATH"] = str(Path(candidate).parent) + os.pathsep + os.environ.get("PATH", "")
            return


def tesseract_available() -> bool:
    try:
        import pytesseract

        _configure_tesseract()
        pytesseract.get_tesseract_version()
        return True
    except Exception:
        return False


_TESS_CONFIGS = (
    "--oem 3 --psm 6 -c preserve_interword_spaces=1",
    "--oem 3 --psm 4 -c preserve_interword_spaces=1",
    "--oem 3 --psm 11 -c preserve_interword_spaces=1",
)


def _image_tokens_from_data(
    img: Image.Image, *, page: int, transform, tess_config: str = _TESS_CONFIGS[0]
) -> list[OcrToken]:
    import pytesseract

    data = pytesseract.image_to_data(img, config=tess_config, output_type=pytesseract.Output.DICT)
    tokens: list[OcrToken] = []
    n = len(data["text"])
    for i in range(n):
        word = (data["text"][i] or "").strip()
        if not word:
            continue
        conf = float(data["conf"][i])
        if conf < 0:
            continue
        x, y, w, h = int(data["left"][i]), int(data["top"][i]), int(data["width"][i]), int(data["height"][i])
        sx0, sy0, sx1, sy1 = transform.map_bbox_to_source(float(x), float(y), float(x + w), float(y + h))
        tokens.append(
            OcrToken(
                text=word,
                page=page,
                x0=sx0,
                y0=sy0,
                x1=sx1,
                y1=sy1,
                confidence=conf / 100.0,
            )
        )
    return tokens


def ocr_image_structured(path: Path) -> tuple[str, dict, list, list[OcrToken], float, list[str]]:
    """OCR image → normalized text, fields, line items, tokens, latency_ms, preprocess log."""
    started = time.perf_counter()
    _configure_tesseract()
    import pytesseract

    original = Image.open(path).convert("RGB")
    pre = preprocess_for_ocr(original)
    pre_light = preprocess_for_ocr(original, force_enhance=False)
    candidates: list[tuple[str, dict, list, list[OcrToken], list[str]]] = []
    for variant, label in ((pre, "enhanced"), (pre_light, "light")):
        work_img = variant.image
        try:
            osd = pytesseract.image_to_osd(work_img, output_type=pytesseract.Output.DICT)
            osd_rot = float(osd.get("rotate", 0) or 0)
            if osd_rot and osd_rot != 360:
                work_img = work_img.rotate(-osd_rot, expand=True, fillcolor="white")
        except Exception:  # noqa: BLE001
            pass
        for tess_cfg in _TESS_CONFIGS:
            tokens = _image_tokens_from_data(work_img, page=1, transform=variant.transform, tess_config=tess_cfg)
            text, fields, lines = parse_tokens(tokens, provider="tesseract")
            score = (
                len(lines) * 5
                + sum(1 for f in fields.values() if f.raw)
                * 3
                + min(len(text.strip()), 400)
            )
            candidates.append(
                (score, text, fields, lines, tokens, [f"{label}", f"psm:{tess_cfg.split('psm')[1].split()[0]}"] + variant.transform.applied_steps)
            )

    _, text, fields, lines, tokens, steps = max(candidates, key=lambda c: c[0])
    if len(text.strip()) < 20:
        plain = pytesseract.image_to_string(pre.image, config=_TESS_CONFIGS[0])
        text = normalize_ocr_plaintext(plain)
        from prism_intelligence.extractors.deterministic import extract_fields_from_text, extract_line_items

        fields = extract_fields_from_text(text, provider="tesseract")
        lines = extract_line_items(text, provider="tesseract")

    latency = (time.perf_counter() - started) * 1000
    return text, fields, lines, tokens, latency, steps


def ocr_image_to_text(path: Path) -> tuple[str, float]:
    text, _, _, _, latency, _ = ocr_image_structured(path)
    return text, latency