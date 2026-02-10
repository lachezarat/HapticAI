import asyncio
import json
import logging
from typing import Optional

from fastapi import APIRouter, HTTPException, BackgroundTasks
from pydantic import BaseModel
from sse_starlette.sse import EventSourceResponse

from ..models.pipeline import job_store, PipelineStage, persist_job
from ..services.pipeline import run_pipeline
from ..services.ai_editor import ai_edit_timeline
from ..models.haptic import is_no_op

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("/pipeline/{job_id}/start")
async def start_pipeline(job_id: str, background_tasks: BackgroundTasks):
    if job_id not in job_store:
        raise HTTPException(404, "Job not found")

    job = job_store[job_id]
    if job.stage not in (PipelineStage.UPLOADING, PipelineStage.ERROR):
        raise HTTPException(400, f"Pipeline already in stage: {job.stage}")

    background_tasks.add_task(run_pipeline, job_id)

    return {"job_id": job_id, "status": "started"}


@router.get("/pipeline/{job_id}/status")
async def pipeline_status(job_id: str):
    if job_id not in job_store:
        raise HTTPException(404, "Job not found")

    job = job_store[job_id]
    return {
        "job_id": job.job_id,
        "stage": job.stage.value,
        "progress": job.progress,
        "message": job.message,
        "error": job.error,
    }


@router.get("/pipeline/{job_id}/stream")
async def pipeline_stream(job_id: str):
    if job_id not in job_store:
        raise HTTPException(404, "Job not found")

    async def event_generator():
        last_stage = None
        last_progress = -1.0
        last_log_count = 0
        while True:
            if job_id not in job_store:
                break

            job = job_store[job_id]
            log_count = len(job.log_entries)
            if job.stage != last_stage or abs(job.progress - last_progress) > 0.01 or log_count != last_log_count:
                last_stage = job.stage
                last_progress = job.progress
                # Send only the last 50 log entries to keep payload reasonable
                recent_logs = [
                    {"timestamp": e.timestamp, "level": e.level, "message": e.message}
                    for e in job.log_entries[-50:]
                ]
                last_log_count = log_count
                yield {
                    "event": "status",
                    "data": json.dumps({
                        "stage": job.stage.value,
                        "progress": job.progress,
                        "message": job.message,
                        "error": job.error,
                        "log_entries": recent_logs,
                    }),
                }

            if job.stage in (PipelineStage.COMPLETE, PipelineStage.ERROR):
                break

            await asyncio.sleep(0.5)

    return EventSourceResponse(event_generator())


class AiEditRequest(BaseModel):
    prompt: str
    scene_scope: Optional[int] = None


@router.post("/pipeline/{job_id}/ai-edit")
async def ai_edit(job_id: str, req: AiEditRequest):
    if job_id not in job_store:
        raise HTTPException(404, "Job not found")

    job = job_store[job_id]
    if job.stage != PipelineStage.COMPLETE or job.timeline is None:
        raise HTTPException(400, "Pipeline must be complete before editing")

    try:
        result = await ai_edit_timeline(
            prompt=req.prompt,
            timeline=job.timeline,
            scene_scope=req.scene_scope,
        )

        # Update the stored timeline with the new events
        new_events = result["events"]
        new_events = [e for e in new_events if not is_no_op(e)]
        job.timeline.events = new_events
        job.timeline.metadata.total_events = len(new_events)

        persist_job(job)

        return {
            "summary": result["summary"],
            "events_modified": result["events_modified"],
            "events_added": result["events_added"],
            "events_removed": result["events_removed"],
            "total_events": len(new_events),
            "events": [
                {
                    "timestamp_ms": e.timestamp_ms,
                    "duration_ms": e.duration_ms,
                    "effect_type": e.effect_type.value,
                    "intensity": e.intensity,
                    "motion": {
                        "pitch": e.motion.pitch,
                        "yaw": e.motion.yaw,
                        "heave": e.motion.heave,
                    },
                    "environment": {
                        "wind": e.environment.wind,
                        "water": e.environment.water,
                        "fog": e.environment.fog,
                        "strobe": e.environment.strobe,
                        "scent": e.environment.scent.value,
                    },
                    "reasoning": e.reasoning,
                }
                for e in new_events
            ],
        }
    except Exception as e:
        logger.error(f"AI edit failed for job {job_id}: {e}")
        raise HTTPException(500, f"AI edit failed: {str(e)}")
