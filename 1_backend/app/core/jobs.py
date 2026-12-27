from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timezone
from uuid import uuid4

from app.core.config import settings
from app.core.models import JobRequest
from app.core.storage import SQLiteStorage, StorageBackend


@dataclass
class Job:
    id: str
    request: JobRequest
    status: str = "queued"
    stage: str | None = None
    error: str | None = None
    report: dict | None = None
    events: list[dict] = field(default_factory=list)
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    condition: asyncio.Condition = field(default_factory=asyncio.Condition)


class JobStore:
    """Manages active job wakeups and persists jobs/events/reports to StorageBackend."""

    def __init__(self, storage: StorageBackend | None = None) -> None:
        self.storage: StorageBackend = storage or SQLiteStorage(settings.database_path)
        self.jobs: dict[str, Job] = {}

    def create(self, request: JobRequest) -> Job:
        job = Job(id=str(uuid4()), request=request)
        self.jobs[job.id] = job
        self.storage.save_job(
            job.id,
            request.model_dump(),
            job.status,
            job.stage,
            job.error,
            None,
        )
        return job

    def get(self, job_id: str) -> Job | None:
        if job_id in self.jobs:
            return self.jobs[job_id]
        row = self.storage.get_job(job_id)
        if not row:
            return None
        events = self.storage.get_events(job_id)
        job = Job(
            id=row["id"],
            request=JobRequest.model_validate(row["request"]),
            status=row["status"],
            stage=row["stage"],
            error=row["error"],
            report=row["report"],
            events=events,
        )
        self.jobs[job_id] = job
        return job

    def save_state(self, job: Job) -> None:
        self.storage.save_job(
            job.id,
            job.request.model_dump(),
            job.status,
            job.stage,
            job.error,
            job.report,
        )

    async def publish(
        self,
        job: Job,
        status: str,
        stage: str,
        message: str,
        scope: str | None = None,
    ) -> None:
        job.status = status
        job.stage = stage
        seq = len(job.events) + 1
        event = {
            "id": seq,
            "status": status,
            "stage": stage,
            "message": message,
            "scope": scope,
        }
        job.events.append(event)
        self.storage.append_event(job.id, seq, status, stage, message, scope)
        self.save_state(job)
        async with job.condition:
            job.condition.notify_all()


store = JobStore()
