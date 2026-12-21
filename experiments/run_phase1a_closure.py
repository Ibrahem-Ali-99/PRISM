"""Phase 1A closure benchmarks: warm Docling, Ollama GPU metrics, CUDA probe."""

from __future__ import annotations

import json
import os
import subprocess
import threading
import time
from pathlib import Path

import httpx
import pdfplumber
import psutil

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = Path(__file__).resolve().parent / "output"
SAMPLE_PDF = ROOT / "benchmarks" / "samples" / "synthetic_invoice_text.pdf"
SAMPLE_PNG = ROOT / "benchmarks" / "samples" / "synthetic_invoice_scan.png"
OLLAMA_MODEL = "qwen2.5vl:3b"
OLLAMA_HOST = "http://127.0.0.1:11434"
CUDA_PROBE_VENV = ROOT / ".venv-cuda-probe"


def bench_docling_warm() -> dict:
    from docling.document_converter import DocumentConverter

    init_started = time.perf_counter()
    converter = DocumentConverter()
    init_ms = round((time.perf_counter() - init_started) * 1000, 2)

    proc_started = time.perf_counter()
    result = converter.convert(str(SAMPLE_PDF))
    text = result.document.export_to_markdown()
    process_ms = round((time.perf_counter() - proc_started) * 1000, 2)

    return {
        "tool": "docling_warm",
        "initialization_ms": init_ms,
        "document_processing_ms": process_ms,
        "total_ms": round(init_ms + process_ms, 2),
        "chars_extracted": len(text),
        "process_rss_mb": round(psutil.Process().memory_info().rss / (1024 * 1024), 2),
    }


def _nvidia_samples(stop: threading.Event, bucket: list[dict]) -> None:
    while not stop.is_set():
        proc = subprocess.run(
            [
                "nvidia-smi",
                "--query-gpu=utilization.gpu,memory.used,memory.total",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            util, mem_used, mem_total = [p.strip() for p in proc.stdout.strip().split(",")]
            bucket.append(
                {
                    "ts": time.time(),
                    "gpu_util_pct": float(util),
                    "vram_used_mib": float(mem_used),
                    "vram_total_mib": float(mem_total),
                }
            )
        stop.wait(0.5)


def bench_ollama_gpu() -> dict:
    import base64

    if not SAMPLE_PNG.exists():
        return {"tool": "ollama_gpu", "skipped": True, "reason": "missing_scan_png"}

    samples: list[dict] = []
    stop = threading.Event()
    sampler = threading.Thread(target=_nvidia_samples, args=(stop, samples), daemon=True)
    sampler.start()

    started = time.perf_counter()
    payload = {
        "model": OLLAMA_MODEL,
        "prompt": "Return vendor and invoice number as JSON.",
        "images": [base64.b64encode(SAMPLE_PNG.read_bytes()).decode("ascii")],
        "stream": False,
    }
    response = httpx.post(f"{OLLAMA_HOST}/api/generate", json=payload, timeout=300.0)
    latency_ms = round((time.perf_counter() - started) * 1000, 2)
    stop.set()
    sampler.join(timeout=2)

    peak_vram = max((s["vram_used_mib"] for s in samples), default=0)
    peak_util = max((s["gpu_util_pct"] for s in samples), default=0)

    return {
        "tool": "ollama_gpu",
        "model": OLLAMA_MODEL,
        "http_status": response.status_code,
        "inference_ms": latency_ms,
        "gpu_samples": len(samples),
        "peak_gpu_util_pct": peak_util,
        "peak_vram_mib": peak_vram,
        "vram_timeline_excerpt": samples[:5] + samples[-5:] if len(samples) > 10 else samples,
    }


def probe_cuda_pytorch() -> dict:
    """Install torch into isolated venv; does not modify main .venv."""
    probe_python = CUDA_PROBE_VENV / "Scripts" / "python.exe"
    if not probe_python.exists():
        subprocess.run(["py", "-3.13", "-m", "venv", str(CUDA_PROBE_VENV)], check=True, cwd=ROOT)
        subprocess.run([str(probe_python), "-m", "pip", "install", "-U", "pip"], check=True)
        # Try CUDA 12.6 wheel index first (driver reports CUDA 13.4 UMD).
        proc = subprocess.run(
            [
                str(probe_python),
                "-m",
                "pip",
                "install",
                "torch",
                "--index-url",
                "https://download.pytorch.org/whl/cu126",
            ],
            capture_output=True,
            text=True,
        )
        if proc.returncode != 0:
            return {
                "tool": "cuda_pytorch_probe",
                "pip_install_ok": False,
                "stderr": proc.stderr[-1500:],
            }

    check = subprocess.run(
        [
            str(probe_python),
            "-c",
            "import torch; "
            "print(torch.__version__); "
            "print(torch.cuda.is_available()); "
            "print(torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'n/a'); "
            "print(torch.cuda.get_device_capability(0) if torch.cuda.is_available() else 'n/a')",
        ],
        capture_output=True,
        text=True,
    )
    lines = (check.stdout or "").strip().splitlines()
    return {
        "tool": "cuda_pytorch_probe",
        "venv": str(CUDA_PROBE_VENV),
        "pip_install_ok": True,
        "torch_version": lines[0] if len(lines) > 0 else None,
        "cuda_available": lines[1] if len(lines) > 1 else None,
        "device_name": lines[2] if len(lines) > 2 else None,
        "compute_capability": lines[3] if len(lines) > 3 else None,
        "probe_stderr": check.stderr[-500:] if check.stderr else "",
        "note": "Main .venv unchanged; adopt CUDA build only after review.",
    }


def main() -> None:
    if not SAMPLE_PDF.exists():
        subprocess.run(["py", "-3.13", str(ROOT / "benchmarks" / "generate_samples.py")], check=True)

    report = {
        "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "pdfplumber_sanity_ms": None,
        "runs": [],
    }
    t0 = time.perf_counter()
    with pdfplumber.open(SAMPLE_PDF) as pdf:
        _ = pdf.pages[0].extract_text()
    report["pdfplumber_sanity_ms"] = round((time.perf_counter() - t0) * 1000, 2)

    report["runs"].append(bench_docling_warm())
    report["runs"].append(bench_ollama_gpu())
    if not os.environ.get("PRISM_SKIP_CUDA_PROBE"):
        report["runs"].append(probe_cuda_pytorch())
    else:
        report["runs"].append({"tool": "cuda_pytorch_probe", "skipped": True})

    OUTPUT.mkdir(parents=True, exist_ok=True)
    out = OUTPUT / "phase1a_closure.json"
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(out.read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()