"""Phase 7 isolated OCR/VLM probes for RTX 5070 (does not modify main .venv)."""

from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "experiments" / "output" / "phase7_ocr_rtx_probe.json"
SAMPLES = [
    ROOT / "benchmarks" / "suite" / "development" / "family_00" / "invoice_00_03.png",
    ROOT / "benchmarks" / "suite" / "development" / "family_00" / "invoice_00_00.pdf",
]

VENV_CUDA = ROOT / ".venv-cuda-probe"
VENV_DOCLING = ROOT / ".venv-ocr-probe"


def _run(py: Path, code: str, *, timeout: int = 300) -> dict:
    t0 = time.perf_counter()
    proc = subprocess.run(
        [str(py), "-c", code],
        capture_output=True,
        text=True,
        timeout=timeout,
        cwd=str(ROOT),
    )
    return {
        "returncode": proc.returncode,
        "seconds": round(time.perf_counter() - t0, 2),
        "stdout": (proc.stdout or "").strip()[-2000:],
        "stderr": (proc.stderr or "").strip()[-2000:],
    }


def probe_main_venv() -> dict:
    import importlib.util

    py = ROOT / ".venv" / "Scripts" / "python.exe"
    result: dict = {"python": str(py)}
    for name in ("paddleocr", "rapidocr_onnxruntime", "docling", "pypdfium2"):
        spec = importlib.util.find_spec(name)
        result[f"import_{name}"] = spec is not None
    if py.exists():
        result["tesseract_hybrid"] = _run(
            py,
            "from pathlib import Path; from prism_intelligence.pipeline import run_hybrid_extraction; "
            f"p=Path(r'{SAMPLES[0]}'); r=run_hybrid_extraction(p); "
            "print(len(r.fields), r.processing.providers_used)",
        )
    return result


def probe_cuda_torch() -> dict:
    py = VENV_CUDA / "Scripts" / "python.exe"
    if not py.exists():
        return {"status": "missing_venv", "hint": "see experiments/output/cuda_pytorch_probe.json"}
    return _run(
        py,
        "import torch; print(torch.__version__, torch.cuda.is_available(), "
        "torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'cpu')",
    )


def ensure_docling_venv() -> Path:
    py = VENV_DOCLING / "Scripts" / "python.exe"
    if not py.exists():
        subprocess.run([sys.executable, "-m", "venv", str(VENV_DOCLING)], check=True)
        subprocess.run(
            [str(py), "-m", "pip", "install", "-q", "torch==2.5.1", "docling", "pdfplumber"],
            check=True,
        )
    return py


def probe_docling_sample(py: Path) -> dict:
    code = (
        "from pathlib import Path; from docling.document_converter import DocumentConverter; "
        f"p=Path(r'{SAMPLES[0]}'); c=DocumentConverter(); "
        "md=c.convert(str(p)).document.export_to_markdown(); print(len(md), md[:120].replace(chr(10),' '))"
    )
    return _run(py, code, timeout=600)


def probe_paddle_isolated() -> dict:
    venv = ROOT / ".venv-paddle-probe"
    py = venv / "Scripts" / "python.exe"
    if not py.exists():
        subprocess.run([sys.executable, "-m", "venv", str(venv)], check=True)
        subprocess.run(
            [
                str(py),
                "-m",
                "pip",
                "install",
                "-q",
                "paddlepaddle",
                "paddleocr",
            ],
            check=True,
            timeout=600,
        )
    code = (
        "from paddleocr import PaddleOCR; from pathlib import Path; "
        f"p=str(Path(r'{SAMPLES[0]}')); o=PaddleOCR(use_angle_cls=True, lang='en', show_log=False); "
        "r=o.ocr(p, cls=True); print(len(r[0]) if r and r[0] else 0)"
    )
    try:
        return _run(py, code, timeout=600)
    except Exception as exc:  # noqa: BLE001
        return {"status": "failed", "error": repr(exc)}


def main() -> None:
    payload = {
        "gpu_note": "RTX 5070 CC 12.0 — prefer cu130+ torch in isolated venv before GPU Docling/Paddle.",
        "samples": [str(p) for p in SAMPLES if p.is_file()],
        "main_venv": probe_main_venv(),
        "cuda_venv": probe_cuda_torch(),
    }
    try:
        doc_py = ensure_docling_venv()
        payload["docling_isolated"] = probe_docling_sample(doc_py)
    except Exception as exc:  # noqa: BLE001
        payload["docling_isolated"] = {"status": "setup_failed", "error": repr(exc)}
    payload["paddle_isolated"] = probe_paddle_isolated()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(json.dumps(payload, indent=2))


if __name__ == "__main__":
    main()