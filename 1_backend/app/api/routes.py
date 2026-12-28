from __future__ import annotations

import asyncio
import json
import logging
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Header, HTTPException, Query
from fastapi.responses import StreamingResponse

from app.core.config import settings
from app.core.jobs import Job, store
from app.core.models import JobRequest
from app.core.security import redact_secrets
from app.demo.citation_case_study import run_citation_case_study
from app.services.analyzer import RepositoryAnalyzer

logger = logging.getLogger("evaloryx.api")
router = APIRouter()


async def execute_job(job: Job) -> None:
    analyzer = RepositoryAnalyzer(storage=store.storage)

    async def progress(status: str, stage: str, message: str, scope: str | None = None) -> None:
        await store.publish(job, status, stage, message, scope)

    try:
        logger.info("job_started job_id=%s local_only=%s", job.id, job.request.local_only)
        await progress("active", "discover", "Job accepted; preparing repository discovery", "all")
        report = await analyzer.run(job.request, progress)
        job.report = report.model_dump(by_alias=True)
        await progress("complete", "report", "Evidence report is ready", "all")
        logger.info(
            "job_completed job_id=%s candidates=%d duration_ms=%s",
            job.id,
            len(report.candidates),
            report.metrics.duration_ms if report.metrics else None,
        )
    except Exception as exc:
        job.error = redact_secrets(f"{type(exc).__name__}: {str(exc)[:300]}")
        logger.warning("job_failed job_id=%s error=%s", job.id, job.error)
        await progress("failed", job.stage or "report", "The analysis job failed", "all")


@router.post("/jobs", status_code=202)
async def create_job(payload: JobRequest, background_tasks: BackgroundTasks):
    if store.active_count() >= settings.max_active_jobs and not payload.idempotency_key:
        raise HTTPException(
            status_code=429,
            detail="Too many active analysis jobs; retry shortly.",
            headers={"Retry-After": "5"},
        )
    job = store.create(payload)
    if job.status == "queued" and not job.events:
        background_tasks.add_task(execute_job, job)
    return {"job_id": job.id}


@router.get("/jobs/{job_id}")
async def get_job(job_id: str):
    job = store.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return {
        "job_id": job.id,
        "status": job.status,
        "stage": job.stage,
        "error": job.error,
    }


@router.get("/jobs/{job_id}/events")
async def job_events(
    job_id: str,
    last_event_id: str | None = Header(default=None, alias="Last-Event-ID"),
    cursor_param: int | None = Query(default=None, alias="last_event_id", ge=0),
):
    job = store.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    start_cursor = 0
    if cursor_param is not None:
        start_cursor = cursor_param
    elif last_event_id and last_event_id.isdigit():
        start_cursor = int(last_event_id)

    async def stream():
        cursor = max(0, min(start_cursor, len(job.events)))
        while True:
            while cursor < len(job.events):
                event = job.events[cursor]
                cursor += 1
                eid = event.get("id", cursor)
                yield f"id: {eid}\ndata: {json.dumps(event)}\n\n"
            if job.status in {"complete", "failed"}:
                break
            try:
                async with job.condition:
                    await asyncio.wait_for(job.condition.wait(), timeout=15)
            except asyncio.TimeoutError:
                yield ": keep-alive\n\n"

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/jobs/{job_id}/report")
async def get_report(job_id: str):
    job = store.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    if job.status in {"queued", "active"}:
        raise HTTPException(status_code=409, detail="Job is still running")
    if job.status == "failed":
        raise HTTPException(status_code=500, detail=job.error or "Job failed")
    return job.report


@router.get("/examples/source-citations")
async def get_illustrative_example():
    """Serve the shared illustrative blueprint example from examples/source-citations.json."""
    example_path = Path(__file__).resolve().parents[3] / "examples" / "source-citations.json"
    if not example_path.exists():
        raise HTTPException(status_code=404, detail="Illustrative example file not found")
    return json.loads(example_path.read_text(encoding="utf-8"))


@router.post("/demo/citation-case-study")
async def run_citation_demo():
    """Run the deterministic analyzer over the clearly labeled fictional A-E case study."""
    report = await run_citation_case_study()
    return report.model_dump(by_alias=True)
