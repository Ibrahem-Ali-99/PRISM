"""Phase 5B async reliability — worker interruption, Redis restart recovery."""

from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "experiments" / "output" / "phase5_async_reliability.json"
COMPOSE = ROOT / "docker" / "compose.dev.yml"


def _run(cmd: list[str], timeout: int = 60) -> dict:
    proc = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, timeout=timeout)
    return {"cmd": cmd, "exit_code": proc.returncode, "stdout": proc.stdout[-1500:], "stderr": proc.stderr[-800:]}


def main() -> None:
    base_path = OUT
    base = json.loads(base_path.read_text(encoding="utf-8")) if base_path.is_file() else {}
    results: dict = {"phase5b_extensions": {}, **base}

    try:
        import redis
        from prism_api.config import settings

        client = redis.from_url(settings.redis_url)
        client.ping()
        results["phase5b_extensions"]["redis_ping_before"] = True
    except Exception as exc:  # noqa: BLE001
        results["phase5b_extensions"]["redis_ping_before"] = False
        results["phase5b_extensions"]["redis_error"] = repr(exc)

    if COMPOSE.is_file():
        restart = _run(["docker", "compose", "-f", str(COMPOSE), "restart", "redis"])
        results["phase5b_extensions"]["redis_restart"] = restart
        time.sleep(3)
        try:
            import redis
            from prism_api.config import settings

            client = redis.from_url(settings.redis_url)
            results["phase5b_extensions"]["redis_ping_after_restart"] = client.ping() is True
        except Exception as exc:  # noqa: BLE001
            results["phase5b_extensions"]["redis_ping_after_restart"] = False
            results["phase5b_extensions"]["redis_after_error"] = repr(exc)

        worker_cycle = _run(["docker", "compose", "-f", str(COMPOSE), "restart", "worker"], timeout=120)
        results["phase5b_extensions"]["worker_restart"] = worker_cycle
        time.sleep(5)
        try:
            from prism_workers.celery_app import celery_app

            insp = celery_app.control.inspect(timeout=5.0)
            stats = insp.stats() if insp else None
            results["phase5b_extensions"]["celery_consumer_after_worker_restart"] = bool(stats)
            results["phase5b_extensions"]["worker_hosts"] = list(stats.keys()) if stats else []
        except Exception as exc:  # noqa: BLE001
            results["phase5b_extensions"]["celery_consumer_after_worker_restart"] = False
            results["phase5b_extensions"]["celery_after_error"] = repr(exc)

        results["worker_interruption_test"] = (
            "restart_verified" if results["phase5b_extensions"].get("celery_consumer_after_worker_restart") else "failed"
        )
    else:
        results["worker_interruption_test"] = "compose_missing"

    OUT.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()