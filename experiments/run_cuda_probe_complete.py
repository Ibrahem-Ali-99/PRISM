"""Complete CUDA PyTorch probe in isolated venv without touching main .venv."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VENV = ROOT / ".venv-cuda-probe"
PYTHON = VENV / "Scripts" / "python.exe"
OUTPUT = Path(__file__).resolve().parent / "output" / "cuda_pytorch_probe.json"


def main() -> None:
    result: dict = {
        "tool": "cuda_pytorch_probe",
        "venv": str(VENV),
        "main_venv_unchanged": True,
    }
    if not PYTHON.exists():
        subprocess.run([sys.executable, "-m", "venv", str(VENV)], check=True)
    subprocess.run(
        [str(PYTHON), "-m", "pip", "install", "-q", "torch", "--index-url", "https://download.pytorch.org/whl/cu126"],
        check=False,
    )
    probe = subprocess.run(
        [
            str(PYTHON),
            "-c",
            "import json,torch; print(json.dumps({"
            "'cuda_available': torch.cuda.is_available(),"
            "'device_count': torch.cuda.device_count(),"
            "'device_name': torch.cuda.get_device_name(0) if torch.cuda.is_available() else None,"
            "'torch_version': torch.__version__,"
            "'capability': list(torch.cuda.get_device_capability(0)) if torch.cuda.is_available() else None"
            "}))",
        ],
        capture_output=True,
        text=True,
    )
    if probe.returncode == 0:
        result.update(json.loads(probe.stdout.strip()))
        result["status"] = "complete"
    else:
        result["status"] = "failed"
        result["stderr"] = probe.stderr[-2000:]
    OUTPUT.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()