import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from prism_api.config import settings
from prism_api.db import SessionLocal
from prism_api.routers import (
    approvals,
    audit,
    auth,
    benchmarks,
    catalog,
    documents,
    exceptions,
    integrations,
    jobs,
    metrics,
    purchases,
    reconciliation,
)
from prism_api.services.job_queue import recover_document_jobs


def _recover_once() -> None:
    with SessionLocal() as db:
        recover_document_jobs(db)


async def _recover_forever(interval: int) -> None:
    while True:
        await asyncio.sleep(interval)
        try:
            await asyncio.to_thread(_recover_once)
        except Exception:
            logging.getLogger(__name__).exception("job recovery failed")


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    interval = settings.job_recovery_interval_seconds
    task = asyncio.create_task(_recover_forever(interval)) if interval else None
    yield
    if task:
        task.cancel()


app = FastAPI(title="PRISM API", version="0.4.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router, prefix="/api/v1")
app.include_router(documents.router, prefix="/api/v1")
app.include_router(metrics.router, prefix="/api/v1")
app.include_router(audit.router, prefix="/api/v1")
app.include_router(jobs.router, prefix="/api/v1")
app.include_router(catalog.router, prefix="/api/v1")
app.include_router(purchases.router, prefix="/api/v1")
app.include_router(reconciliation.router, prefix="/api/v1")
app.include_router(exceptions.router, prefix="/api/v1")
app.include_router(approvals.router, prefix="/api/v1")
app.include_router(integrations.router, prefix="/api/v1")
app.include_router(benchmarks.router, prefix="/api/v1")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/health/operations")
def health_operations() -> dict:
    """Redis/Celery readiness for async document and ERP jobs (no tenant data)."""
    redis_ok = False
    redis_error: str | None = None
    celery_workers = 0
    celery_error: str | None = None
    try:
        import redis

        from prism_api.config import settings

        client = redis.from_url(settings.redis_url)
        redis_ok = client.ping() is True
    except Exception as exc:  # noqa: BLE001
        redis_error = repr(exc)
    try:
        from prism_workers.celery_app import celery_app

        insp = celery_app.control.inspect(timeout=2.0)
        stats = insp.stats() if insp else None
        celery_workers = len(stats) if stats else 0
    except Exception as exc:  # noqa: BLE001
        celery_error = repr(exc)
    return {
        "redis_ok": redis_ok,
        "redis_error": redis_error,
        "celery_workers": celery_workers,
        "celery_error": celery_error,
        "async_ready": redis_ok and celery_workers > 0,
    }