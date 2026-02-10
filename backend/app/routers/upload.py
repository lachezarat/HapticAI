import os
import uuid
import shutil

from fastapi import APIRouter, UploadFile, File, HTTPException
from fastapi.responses import FileResponse

from ..config import get_settings
from ..models.pipeline import JobState, PipelineStage, job_store

router = APIRouter()

ALLOWED_EXTENSIONS = {".mp4", ".webm", ".mov", ".avi", ".mkv"}


@router.get("/jobs")
async def list_jobs():
    """Return completed jobs for the history sidebar."""
    jobs = []
    for job in job_store.values():
        if job.stage != PipelineStage.COMPLETE or job.timeline is None:
            continue
        jobs.append({
            "job_id": job.job_id,
            "video_filename": job.video_filename or "Untitled",
            "created_at": job.created_at.isoformat(),
            "event_count": job.timeline.metadata.total_events,
            "video_duration_ms": job.timeline.metadata.video_duration_ms,
        })
    jobs.sort(key=lambda j: j["created_at"], reverse=True)
    return jobs


@router.post("/upload")
async def upload_video(file: UploadFile = File(...)):
    ext = os.path.splitext(file.filename or "")[1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(400, f"Unsupported format: {ext}. Allowed: {ALLOWED_EXTENSIONS}")

    settings = get_settings()
    job_id = str(uuid.uuid4())[:8]
    job_dir = os.path.join(settings.upload_dir, job_id)
    os.makedirs(job_dir, exist_ok=True)

    video_path = os.path.join(job_dir, f"input{ext}")
    with open(video_path, "wb") as f:
        shutil.copyfileobj(file.file, f)

    file_size_mb = os.path.getsize(video_path) / (1024 * 1024)
    if file_size_mb > settings.max_video_size_mb:
        os.remove(video_path)
        raise HTTPException(400, f"File too large: {file_size_mb:.1f}MB (max {settings.max_video_size_mb}MB)")

    job = JobState(
        job_id=job_id,
        stage=PipelineStage.UPLOADING,
        video_path=video_path,
        video_filename=file.filename,
        message="Video uploaded successfully",
    )
    job_store[job_id] = job

    return {"job_id": job_id, "filename": file.filename, "size_mb": round(file_size_mb, 2)}


@router.get("/video/{job_id}")
async def serve_video(job_id: str):
    if job_id not in job_store:
        raise HTTPException(404, "Job not found")

    job = job_store[job_id]
    if not job.video_path or not os.path.exists(job.video_path):
        raise HTTPException(404, "Video file not found")

    ext = os.path.splitext(job.video_path)[1].lower()
    media_types = {
        ".mp4": "video/mp4",
        ".webm": "video/webm",
        ".mov": "video/quicktime",
        ".avi": "video/x-msvideo",
        ".mkv": "video/x-matroska",
    }

    return FileResponse(
        job.video_path,
        media_type=media_types.get(ext, "video/mp4"),
        filename=job.video_filename or f"video{ext}",
    )
