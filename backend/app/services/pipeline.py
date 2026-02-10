import time
import logging
import traceback
import os

from ..models.pipeline import job_store, PipelineStage, JobState, LogEntry, persist_job
from ..models.haptic import HapticTimeline, TimelineMetadata
from ..config import get_settings
from .video_processor import extract_audio, get_video_duration_ms, split_into_segments
from .physics_reasoner import analyze_narrative, generate_haptics
from .audio_aligner import align_events

logger = logging.getLogger(__name__)


def _update_job(job_id: str, stage: PipelineStage, progress: float, message: str, level: str = "info"):
    if job_id in job_store:
        job = job_store[job_id]
        job.stage = stage
        job.progress = progress
        job.message = message
        job.log_entries.append(LogEntry(level=level, message=message))


async def run_pipeline(job_id: str):
    """Orchestrate the two-pass Gemini 3 Pro haptic generation pipeline."""
    if job_id not in job_store:
        logger.error(f"Job {job_id} not found")
        return

    job = job_store[job_id]
    settings = get_settings()
    start_time = time.time()

    try:
        job_dir = os.path.dirname(job.video_path)

        # --- Extract Audio ---
        _update_job(job_id, PipelineStage.EXTRACTING_AUDIO, 0.05, "Extracting audio from video...")
        logger.info(f"[{job_id}] Extracting audio...")

        audio_path = extract_audio(job.video_path, job_dir)
        job.audio_path = audio_path
        video_duration_ms = get_video_duration_ms(job.video_path)

        _update_job(job_id, PipelineStage.EXTRACTING_AUDIO, 0.08, "Audio extracted successfully")

        # --- Split Video into Segments ---
        _update_job(job_id, PipelineStage.SPLITTING_VIDEO, 0.10, "Splitting video into segments for 24 FPS analysis...")
        logger.info(f"[{job_id}] Splitting video into overlapping segments...")

        segment_files = split_into_segments(
            job.video_path,
            job_dir,
            segment_duration_sec=settings.segment_duration_sec,
            overlap_sec=settings.segment_overlap_sec,
        )

        _update_job(
            job_id, PipelineStage.SPLITTING_VIDEO, 0.15,
            f"Split into {len(segment_files)} segments"
        )

        # --- Pass 1: Narrative Context (Gemini 3 Pro, 1 FPS, full video) ---
        _update_job(
            job_id, PipelineStage.ANALYZING_NARRATIVE, 0.18,
            "Pass 1: Uploading video to Gemini Files API..."
        )
        logger.info(f"[{job_id}] Pass 1: Narrative analysis with Gemini 3 Pro...")

        def _on_narrative_progress(message: str):
            _update_job(job_id, PipelineStage.ANALYZING_NARRATIVE, 0.20, message)

        segments, narrative_summary = await analyze_narrative(
            job.video_path, video_duration_ms, progress_callback=_on_narrative_progress
        )
        job.segments = segments

        _update_job(
            job_id, PipelineStage.ANALYZING_NARRATIVE, 0.30,
            f"Pass 1 complete: {len(segments)} scene segments, narrative context ready"
        )

        # --- Pass 2: Frame-Precise Haptics (Gemini 3 Pro, 24 FPS, per-segment) ---
        total_segs = len(segment_files)
        _update_job(
            job_id, PipelineStage.GENERATING_HAPTICS, 0.35,
            f"Pass 2: Generating haptic events at {settings.video_fps} FPS — 0/{total_segs} segments..."
        )
        logger.info(f"[{job_id}] Pass 2: Frame-precise haptic generation at {settings.video_fps} FPS ({total_segs} segments)...")

        def _on_segment_progress(seg_done: int, seg_total: int, events_so_far: int, message: str):
            # Map segment progress to 0.35 → 0.75 range
            seg_progress = 0.35 + (seg_done / seg_total) * 0.40 if seg_total > 0 else 0.35
            _update_job(job_id, PipelineStage.GENERATING_HAPTICS, seg_progress, message)

        raw_events = await generate_haptics(
            segment_files, narrative_summary, segments,
            progress_callback=_on_segment_progress,
        )

        _update_job(
            job_id, PipelineStage.GENERATING_HAPTICS, 0.75,
            f"Pass 2 complete: {len(raw_events)} raw haptic events"
        )

        # --- Post-Processing: Audio Micro-Timing (librosa) ---
        _update_job(job_id, PipelineStage.ALIGNING_AUDIO, 0.80, "Snapping events to audio transients...")
        logger.info(f"[{job_id}] Post-processing: Audio alignment with librosa...")

        final_events = await align_events(audio_path, raw_events)

        _update_job(job_id, PipelineStage.ALIGNING_AUDIO, 0.92, f"Aligned {len(final_events)} haptic events")

        # --- Build Final Timeline ---
        processing_time = time.time() - start_time
        timeline = HapticTimeline(
            events=final_events,
            metadata=TimelineMetadata(
                video_duration_ms=video_duration_ms,
                total_events=len(final_events),
                scene_segments=segments,
                narrative_summary=narrative_summary,
                processing_time_sec=round(processing_time, 2),
                pro_model=settings.pro_model,
                video_fps=settings.video_fps,
                total_segments=len(segment_files),
            ),
        )

        job.timeline = timeline
        _update_job(
            job_id, PipelineStage.COMPLETE, 1.0,
            f"Complete! {len(final_events)} haptic events generated in {processing_time:.1f}s"
        )

        logger.info(f"[{job_id}] Pipeline complete: {len(final_events)} events in {processing_time:.1f}s")

        persist_job(job)

    except Exception as e:
        logger.error(f"[{job_id}] Pipeline failed: {e}")
        logger.error(traceback.format_exc())
        if job_id in job_store:
            job = job_store[job_id]
            job.stage = PipelineStage.ERROR
            job.error = str(e)
            job.message = f"Pipeline failed: {str(e)}"
