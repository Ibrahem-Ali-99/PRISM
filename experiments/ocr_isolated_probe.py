"""Probe Docling/RapidOCR with torch<2.6 in isolated venv (does not modify main .venv)."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VENV = ROOT / ".venv-ocr-probe"
OUT = Path(__file__).resolve().parent / "output" / "phase2b_ocr_resolution.json"
SAMPLE = ROOT / "benchmarks" / "suite" / "development" / "family_00" / "invoice_00_03.png"


def main() -> None:
    result = {"venv": str(VENV), "main_venv_unchanged": True}
    py = VENV / "Scripts" / "python.exe"
    if not py.exists():
        subprocess.run([sys.executable, "-m", "venv", str(VENV)], check=True)
        subprocess.run([str(py), "-m", "pip", "install", "-q", "torch==2.5.1", "docling", "pdfplumber"], check=True)
    script = (
        "from pathlib import Path; from docling.document_converter import DocumentConverter; "
        f"p=Path(r'{SAMPLE}'); c=DocumentConverter(); t=c.convert(str(p)).document.export_to_markdown(); "
        "print(len(t))"
    )
    proc = subprocess.run([str(py), "-c", script], capture_output=True, text=True)
    result["sample_png"] = str(SAMPLE)
    result["returncode"] = proc.returncode
    if proc.returncode == 0:
        result["status"] = "docling_ocr_works_with_torch_2_5_1"
        result["chars"] = int(proc.stdout.strip())
    else:
        result["status"] = "failed"
        result["stderr_tail"] = proc.stderr[-1500:]
    result["root_cause"] = (
        "PyTorch 2.6+ defaults torch.load(weights_only=True); RapidOCR checkpoints in Docling path use legacy format."
    )
    result["production_recommendation"] = (
        "Run OCR in subprocess/isolated venv with torch==2.5.1, install system Tesseract, or use structured Ollama for scans."
    )
    OUT.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()