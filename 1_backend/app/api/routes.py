from __future__ import annotations

import asyncio
import json
import logging
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Header, HTTPException, Query
from fastapi.responses import StreamingResponse

from app.citations import build_validated_permalink
from app.core.config import settings
from app.core.jobs import Job, store
from app.core.models import (
    EvidenceReport,
    IndexSearchHit,
    IndexSearchResponse,
    JobCreated,
    JobRequest,
    JobStatus,
    ParsedInputResponse,
    ParseInputRequest,
    ScoutResponse,
)
from app.core.security import redact_secrets
from app.demo.citation_case_study import run_citation_case_study
from app.services.analyzer import RepositoryAnalyzer
from app.services.input_parser import parse_user_input
from app.services.scout import run_fast_scout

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


@router.post("/jobs", status_code=202, response_model=JobCreated)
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


@router.get("/jobs/{job_id}", response_model=JobStatus)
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


@router.get("/jobs/{job_id}/report", response_model=EvidenceReport)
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


@router.post("/inputs/parse", response_model=ParsedInputResponse)
async def parse_input_endpoint(payload: ParseInputRequest):
    """Normalize text, Markdown/Mermaid, JSON/graphs, or GitHub URLs (with optional low-token AI refinement)."""
    parsed = parse_user_input(payload)
    if payload.local_only or parsed.detected_format in {"repo_url", "json"}:
        return parsed

    from app.services.llm import ConfigurableLLMClient

    llm = ConfigurableLLMClient()
    if not llm.status(local_only=payload.local_only).available:
        return parsed

    ai_norm = await llm.normalize_input(
        raw_content=payload.content,
        filename=payload.filename,
        deterministic_summary={
            "detected_format": parsed.detected_format,
            "query": parsed.query,
            "required": parsed.required,
            "preferred": parsed.preferred,
            "stack": parsed.stack,
            "slot_labels": [s.label for s in parsed.slots],
        },
        local_only=payload.local_only,
    )
    if ai_norm is None:
        if llm.last_error:
            parsed.warnings.append(f"AI input normalizer skipped ({llm.last_error}); kept deterministic parse.")
        return parsed

    if ai_norm.query.strip():
        parsed.query = ai_norm.query.strip()
    if ai_norm.required and not parsed.required:
        parsed.required = [r.strip() for r in ai_norm.required if r.strip()][:10]
    if ai_norm.preferred and not parsed.preferred:
        parsed.preferred = [p.strip() for p in ai_norm.preferred if p.strip()][:8]
    if ai_norm.stack:
        parsed.stack = list(dict.fromkeys([*parsed.stack, *(s.strip() for s in ai_norm.stack if s.strip())]))[:10]
    if ai_norm.clarifying_questions:
        parsed.clarifying_questions = [q.strip() for q in ai_norm.clarifying_questions if q.strip()][:3]
    return parsed


@router.post("/scout", response_model=ScoutResponse)
async def scout_repositories(payload: JobRequest):
    """Stage-1 Fast Scout returning honest unverified candidate leads with context-scoped queries."""
    return await run_fast_scout(payload)


@router.get("/index/search", response_model=IndexSearchResponse)
async def search_indexed_files(
    q: str = Query(..., min_length=2, max_length=200),
    repo: str | None = Query(default=None, max_length=200),
    limit: int = Query(default=20, ge=1, le=50),
):
    """Search every word and symbol across previously inspected repository files offline (SQLite FTS5)."""
    raw_hits, total, engine = store.storage.search_files(q, repo=repo, limit=limit)
    hits: list[IndexSearchHit] = []
    for h in raw_hits:
        line_no = int(h["line_number"])
        permalink = build_validated_permalink(
            repo=h["repo"],
            sha=h["commit_sha"],
            path=h["path"],
            first=line_no,
            last=line_no,
        )
        hits.append(
            IndexSearchHit(
                repo=h["repo"],
                commit_sha=h["commit_sha"],
                path=h["path"],
                symbols=h["symbols"],
                line_number=line_no,
                snippet=h["snippet"],
                permalink=permalink,
            )
        )
    return IndexSearchResponse(
        query=q,
        repo_filter=repo,
        indexed_files_total=total,
        hits=hits,
        engine=engine,  # type: ignore[arg-type]
    )


@router.post("/demo/citation-case-study", response_model=EvidenceReport)
async def run_citation_demo():
    """Run the deterministic analyzer over the clearly labeled fictional A-E case study."""
    report = await run_citation_case_study()
    return report.model_dump(by_alias=True)
