from __future__ import annotations

import tempfile
import time
from pathlib import Path

from prism_intelligence.extractors import paddleocr_provider, ocr_tesseract_provider
from prism_intelligence.extractors.deterministic import extract_fields_from_text, extract_line_items
from prism_intelligence.extractors.docling_provider import extract_with_docling


def extract_text_with_ocr(path: Path) -> tuple[str, dict, list, float, str, list[str]]:
    """Returns text, fields, line_items, latency_ms, provider_name, routing_log."""
    log: list[str] = []
    started = time.perf_counter()

    if ocr_tesseract_provider.tesseract_available() and path.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}:
        try:
            text, fields, lines, _tokens, ocr_ms, pre_steps = ocr_tesseract_provider.ocr_image_structured(path)
            from prism_intelligence.extractors.ocr_text_normalize import normalize_ocr_plaintext
            from prism_intelligence.ocr_normalize import normalize_ocr_text

            text = normalize_ocr_text(normalize_ocr_plaintext(text))
            fields = extract_fields_from_text(text, provider="tesseract")
            lines = extract_line_items(text, provider="tesseract")
            log.append("ocr:tesseract")
            log.extend(f"pre:{s}" for s in pre_steps)
            if len(text.strip()) >= 20:
                return text, fields, lines, ocr_ms or (time.perf_counter() - started) * 1000, "tesseract", log
            log.append("ocr:tesseract_low_text")
        except Exception as exc:  # noqa: BLE001
            log.append(f"ocr:tesseract_error:{exc!r}")

    if paddleocr_provider.paddle_available():
        try:
            work_path = path
            if path.suffix.lower() == ".pdf":
                img = paddleocr_provider.pdf_first_page_to_image(path)
                tmp = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
                img.save(tmp.name)
                work_path = Path(tmp.name)
            text, _ = paddleocr_provider.ocr_image_to_text(work_path)
            log.append("ocr:paddleocr")
            if len(text.strip()) >= 20:
                fields = extract_fields_from_text(text, provider="paddleocr")
                lines = extract_line_items(text, provider="paddleocr")
                return text, fields, lines, (time.perf_counter() - started) * 1000, "paddleocr", log
            log.append("ocr:paddle_low_text")
        except Exception as exc:  # noqa: BLE001
            log.append(f"ocr:paddle_error:{exc!r}")

    try:
        import torch

        major, minor = (int(torch.__version__.split(".")[0]), int(torch.__version__.split(".")[1].split("+")[0]))
        if (major, minor) >= (2, 6):
            log.append("ocr:docling_skipped_torch26_rapidocr_incompatible")
            return "", {}, [], (time.perf_counter() - started) * 1000, "none", log
    except Exception:  # noqa: BLE001
        pass

    try:
        text, fields, lines, latency, _init = extract_with_docling(path)
        log.append("ocr:docling")
        return text, fields, lines, latency, "docling", log
    except Exception as exc:  # noqa: BLE001
        log.append(f"ocr:docling_error:{exc!r}")
        return "", {}, [], (time.perf_counter() - started) * 1000, "none", log