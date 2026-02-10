import json
import logging
import os

from pydantic import BaseModel, Field
from enum import Enum
from typing import Optional
from datetime import datetime, timezone
import time

from .haptic import HapticTimeline, SceneSegment

logger = logging.getLogger(__name__)


class LogEntry(BaseModel):
    timestamp: float = Field(default_factory=time.time)
    level: str = "info"  # info, success, warning, error
    message: str = ""


class PipelineStage(str, Enum):
    UPLOADING = "uploading"
    EXTRACTING_AUDIO = "extracting_audio"
    SPLITTING_VIDEO = "splitting_video"
    ANALYZING_NARRATIVE = "analyzing_narrative"
    GENERATING_HAPTICS = "generating_haptics"
    ALIGNING_AUDIO = "aligning_audio"
    COMPLETE = "complete"
    ERROR = "error"


class JobState(BaseModel):
    job_id: str
    stage: PipelineStage = PipelineStage.UPLOADING
    progress: float = Field(0.0, ge=0.0, le=1.0)
    message: str = ""
    video_path: Optional[str] = None
    audio_path: Optional[str] = None
    segments: list[SceneSegment] = []
    timeline: Optional[HapticTimeline] = None
    error: Optional[str] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    video_filename: Optional[str] = None
    log_entries: list[LogEntry] = []


# In-memory job store
job_store: dict[str, JobState] = {}


def persist_job(job: JobState) -> None:
    """Write job state to a job.json file alongside the video."""
    if not job.video_path:
        return
    job_dir = os.path.dirname(job.video_path)
    path = os.path.join(job_dir, "job.json")
    try:
        data = job.model_dump(mode="json")
        # Drop bulky log entries from the persisted file
        data.pop("log_entries", None)
        with open(path, "w") as f:
            json.dump(data, f, default=str)
        logger.info(f"Persisted job {job.job_id} → {path}")
    except Exception as e:
        logger.warning(f"Failed to persist job {job.job_id}: {e}")


def load_jobs_from_disk(upload_dir: str) -> int:
    """Scan upload_dir for completed jobs and load them into job_store."""
    if not os.path.isdir(upload_dir):
        return 0
    loaded = 0
    for entry in os.scandir(upload_dir):
        if not entry.is_dir():
            continue
        job_json = os.path.join(entry.path, "job.json")
        if not os.path.isfile(job_json):
            continue
        try:
            with open(job_json, "r") as f:
                data = json.load(f)
            # Only restore completed jobs that still have their video file
            if data.get("stage") != PipelineStage.COMPLETE.value:
                continue
            video_path = data.get("video_path")
            if not video_path or not os.path.isfile(video_path):
                continue
            job = JobState(**data)
            job.log_entries = []
            job_store[job.job_id] = job
            loaded += 1
        except Exception as e:
            logger.warning(f"Skipping {job_json}: {e}")
    logger.info(f"Loaded {loaded} completed job(s) from disk")
    return loaded
