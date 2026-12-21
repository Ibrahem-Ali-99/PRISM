"""Phase 1A document extraction feasibility measurements."""

from __future__ import annotations

import json
import os
import subprocess
import time
from pathlib import Path

import pdfplumber
import psutil

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT / "benchmarks" / "samples"
OUTPUT = Path(__file__).resolve().parent / "output"
MANIFEST = SAMPLES / "manifest.json"
TEXT_PDF = SAMPLES / "synthetic_invoice_text.pdf"
SCAN_PNG = SAMPLES / "synthetic_invoice_scan.png"
OLLAMA_MODEL = "qwen2.5vl:3b"
OLLAMA_HOST = "http://127.0.0.1:11434"


def _resource_snapshot() -> dict[str, float | int]:
    proc = psutil.Process()
    mem = psutil.virtual_memory()
    return {
        "process_rss_mb": round(proc.memory_info().rss / (1024 * 1024), 2),
        "system_ram_available_mb": round(mem.available / (1024 * 1024), 2),
    }


def ensure_samples() -> None:
    if not TEXT_PDF.exists():
        subprocess.run(
            ["py", "-3.13", str(ROOT / "benchmarks" / "generate_samples.py")],
            check=True,
            cwd=ROOT,
        )


def run_pdfplumber() -> dict:
    started = time.perf_counter()
    with pdfplumber.open(TEXT_PDF) as pdf:
        pages = [page.extract_text() or "" for page in pdf.pages]
    elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
    text = "\n".join(pages)
    truth = json.loads(MANIFEST.read_text(encoding="utf-8"))["documents"][0]["ground_truth"]
    checks = {
        "vendor": truth["vendor"] in text,
        "invoice_number": truth["invoice_number"] in text,
        "total_due": truth["total_due"] in text,
    }
    return {
        "tool": "pdfplumber",
        "latency_ms": elapsed_ms,
        "chars_extracted": len(text),
        "field_hits": checks,
        "resources_after": _resource_snapshot(),
    }


def run_docling() -> dict:
    started = time.perf_counter()
    try:
        from docling.document_converter import DocumentConverter

        converter = DocumentConverter()
        result = converter.convert(str(TEXT_PDF))
        text = result.document.export_to_markdown()
        elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
        truth = json.loads(MANIFEST.read_text(encoding="utf-8"))["documents"][0]["ground_truth"]
        checks = {
            "vendor": truth["vendor"] in text,
            "invoice_number": truth["invoice_number"] in text,
            "total_due": truth["total_due"] in text,
        }
        return {
            "tool": "docling",
            "latency_ms": elapsed_ms,
            "chars_extracted": len(text),
            "field_hits": checks,
            "error": None,
            "resources_after": _resource_snapshot(),
        }
    except Exception as exc:  # noqa: BLE001 — feasibility capture
        return {
            "tool": "docling",
            "latency_ms": round((time.perf_counter() - started) * 1000, 2),
            "error": repr(exc),
            "resources_after": _resource_snapshot(),
        }


def run_ollama_vision() -> dict:
    import base64

    import httpx

    started = time.perf_counter()
    try:
        health = httpx.get(f"{OLLAMA_HOST}/api/tags", timeout=5.0)
        if health.status_code != 200:
            return {
                "tool": "ollama_vision",
                "model": OLLAMA_MODEL,
                "skipped": True,
                "reason": f"ollama_unreachable_status_{health.status_code}",
            }
        tags = health.json().get("models", [])
        has_model = any(m.get("name", "").startswith(OLLAMA_MODEL.split(":")[0]) for m in tags)
        if OLLAMA_MODEL not in [m.get("name") for m in tags] and not has_model:
            return {
                "tool": "ollama_vision",
                "model": OLLAMA_MODEL,
                "skipped": True,
                "reason": "model_not_installed",
                "installed_models": [m.get("name") for m in tags],
            }

        image_path = SCAN_PNG if SCAN_PNG.exists() else TEXT_PDF
        image_b64 = base64.b64encode(image_path.read_bytes()).decode("ascii")
        payload = {
            "model": OLLAMA_MODEL,
            "prompt": (
                "Extract vendor name, invoice number, PO reference, and total due "
                "from this document. Return JSON only."
            ),
            "images": [image_b64],
            "stream": False,
        }
        response = httpx.post(f"{OLLAMA_HOST}/api/generate", json=payload, timeout=300.0)
        elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
        ctype = response.headers.get("content-type", "")
        body = response.json() if ctype.startswith("application/json") else {}
        return {
            "tool": "ollama_vision",
            "model": OLLAMA_MODEL,
            "http_status": response.status_code,
            "latency_ms": elapsed_ms,
            "response_excerpt": (body.get("response") or "")[:500],
            "error": body.get("error"),
            "resources_after": _resource_snapshot(),
        }
    except Exception as exc:  # noqa: BLE001
        return {
            "tool": "ollama_vision",
            "model": OLLAMA_MODEL,
            "latency_ms": round((time.perf_counter() - started) * 1000, 2),
            "error": repr(exc),
        }


def main() -> None:
    ensure_samples()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    runs = [run_pdfplumber()]
    if not os.environ.get("PRISM_SKIP_DOCLING"):
        runs.append(run_docling())
    else:
        runs.append({"tool": "docling", "skipped": True, "reason": "PRISM_SKIP_DOCLING"})
    runs.append(run_ollama_vision())
    results = {
        "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "sample": str(TEXT_PDF),
        "runs": runs,
    }
    out_path = OUTPUT / "extraction_results.json"
    out_path.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(out_path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()