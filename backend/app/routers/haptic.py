import json

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel

from ..models.pipeline import job_store, PipelineStage, persist_job
from ..models.haptic import HapticEvent, is_no_op

router = APIRouter()


class TimelineUpdateRequest(BaseModel):
    events: list[HapticEvent]


@router.get("/haptic/{job_id}/timeline")
async def get_timeline(job_id: str):
    if job_id not in job_store:
        raise HTTPException(404, "Job not found")

    job = job_store[job_id]
    if job.stage != PipelineStage.COMPLETE or job.timeline is None:
        raise HTTPException(400, f"Pipeline not complete. Current stage: {job.stage.value}")

    return job.timeline.model_dump()


@router.put("/haptic/{job_id}/timeline")
async def update_timeline(job_id: str, req: TimelineUpdateRequest):
    if job_id not in job_store:
        raise HTTPException(404, "Job not found")

    job = job_store[job_id]
    if job.stage != PipelineStage.COMPLETE or job.timeline is None:
        raise HTTPException(400, "Pipeline not complete")

    events = sorted(req.events, key=lambda e: e.timestamp_ms)
    events = [e for e in events if not is_no_op(e)]
    job.timeline.events = events
    job.timeline.metadata.total_events = len(events)

    persist_job(job)

    return job.timeline.model_dump()


@router.get("/haptic/{job_id}/export")
async def export_timeline(job_id: str):
    if job_id not in job_store:
        raise HTTPException(404, "Job not found")

    job = job_store[job_id]
    if job.stage != PipelineStage.COMPLETE or job.timeline is None:
        raise HTTPException(400, "Pipeline not complete")

    timeline_json = json.dumps(job.timeline.model_dump(), indent=2)

    return Response(
        content=timeline_json,
        media_type="application/json",
        headers={
            "Content-Disposition": f'attachment; filename="haptic_timeline_{job_id}.json"'
        },
    )
