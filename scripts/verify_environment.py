"""Emit machine-readable environment verification for Phase 1A."""

from __future__ import annotations

import json
import platform
import shutil
import subprocess
import sys
from pathlib import Path


def _run(cmd: list[str]) -> dict:
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        return {
            "cmd": cmd,
            "ok": proc.returncode == 0,
            "stdout": (proc.stdout or "").strip()[:2000],
            "stderr": (proc.stderr or "").strip()[:500],
        }
    except Exception as exc:  # noqa: BLE001
        return {"cmd": cmd, "ok": False, "error": repr(exc)}


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    report = {
        "platform": platform.platform(),
        "python": sys.version,
        "tools": {
            "node": _run(["node", "--version"]),
            "npm": _run(["npm", "--version"]),
            "docker": _run(["docker", "--version"]),
            "compose": _run(["docker", "compose", "version"]),
            "wsl": _run(["wsl", "--status"]),
            "nvidia_smi": _run(
                [
                    "nvidia-smi",
                    "--query-gpu=name,driver_version,memory.total,compute_cap",
                    "--format=csv",
                ]
            ),
            "ollama": _run(["ollama", "--version"]),
            "ollama_list": _run(["ollama", "list"]),
        },
        "paths": {
            "workspace": str(root),
            "python_shims": [str(p) for p in [
                shutil.which("python"),
                shutil.which("py"),
                shutil.which("python3"),
            ] if p],
        },
    }
    out = root / "experiments" / "output" / "environment.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(out.read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()