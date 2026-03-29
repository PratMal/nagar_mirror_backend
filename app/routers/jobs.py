"""
Jobs Router — View and trigger background jobs.

Endpoints:
  GET  /api/jobs/status  → List scheduled jobs
  POST /api/jobs/trigger/{job_id}  → Manually trigger a job
"""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from datetime import datetime

from app.utils.auth import require_officer
from app.jobs.scheduler import (
    get_scheduled_jobs,
    hourly_grief_update,
    hourly_node_health_refresh,
    nightly_cluster_recompute,
    nightly_daily_report,
    morning_brief_generation,
)
import logging

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/jobs", tags=["Background Jobs"])


class JobStatus(BaseModel):
    id: str
    name: str
    next_run: str | None
    trigger: str


class JobsStatusResponse(BaseModel):
    jobs: list[JobStatus]
    scheduler_running: bool


class TriggerResponse(BaseModel):
    job_id: str
    status: str
    message: str


JOB_FUNCTIONS = {
    "hourly_grief": hourly_grief_update,
    "hourly_health": hourly_node_health_refresh,
    "nightly_clusters": nightly_cluster_recompute,
    "nightly_report": nightly_daily_report,
    "morning_briefs": morning_brief_generation,
}


@router.get("/status", response_model=JobsStatusResponse)
async def get_jobs_status(current_user: dict = Depends(require_officer)):
    """Get status of all scheduled background jobs."""
    from app.jobs.scheduler import scheduler
    
    jobs = get_scheduled_jobs()
    return JobsStatusResponse(
        jobs=[JobStatus(**j) for j in jobs],
        scheduler_running=scheduler.running,
    )


@router.post("/trigger/{job_id}", response_model=TriggerResponse)
async def trigger_job(
    job_id: str,
    current_user: dict = Depends(require_officer),
):
    """Manually trigger a background job."""
    if job_id not in JOB_FUNCTIONS:
        raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found")
    
    try:
        await JOB_FUNCTIONS[job_id]()
        logger.info("Job %s triggered manually by %s", job_id, current_user["sub"])
        return TriggerResponse(
            job_id=job_id,
            status="completed",
            message=f"Job '{job_id}' executed successfully",
        )
    except Exception as e:
        logger.error("Job %s failed: %s", job_id, e)
        raise HTTPException(status_code=500, detail=str(e))
