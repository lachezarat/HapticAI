"""Integration tests for FastAPI endpoints using TestClient."""

import io
import json
import pytest

from fastapi.testclient import TestClient

from app.main import app
from app.models.pipeline import job_store, JobState, PipelineStage
from app.models.haptic import (
    HapticEvent, HapticTimeline, TimelineMetadata,
    MotionVector, EnvironmentEffects, EffectType, ScentType,
)


@pytest.fixture(autouse=True)
def _clear_job_store():
    """Ensure a clean job_store for every test."""
    job_store.clear()
    yield
    job_store.clear()


@pytest.fixture
def client():
    return TestClient(app)


# ---------------------------------------------------------------------------
# Health check
# ---------------------------------------------------------------------------

def test_health(client):
    resp = client.get("/api/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


# ---------------------------------------------------------------------------
# Upload
# ---------------------------------------------------------------------------

def test_upload_rejects_bad_extension(client):
    file = io.BytesIO(b"not a video")
    resp = client.post("/api/upload", files={"file": ("test.txt", file, "text/plain")})
    assert resp.status_code == 400
    assert "Unsupported format" in resp.json()["detail"]


def test_upload_accepts_mp4(client):
    # Tiny valid-ish file (just needs the extension to pass validation)
    file = io.BytesIO(b"\x00" * 100)
    resp = client.post("/api/upload", files={"file": ("clip.mp4", file, "video/mp4")})
    assert resp.status_code == 200
    data = resp.json()
    assert "job_id" in data
    assert data["filename"] == "clip.mp4"


# ---------------------------------------------------------------------------
# Pipeline status
# ---------------------------------------------------------------------------

def test_pipeline_status_missing_job(client):
    resp = client.get("/api/pipeline/nonexistent/status")
    assert resp.status_code == 404


def test_pipeline_start_missing_job(client):
    resp = client.post("/api/pipeline/nonexistent/start")
    assert resp.status_code == 404


# ---------------------------------------------------------------------------
# Haptic timeline CRUD
# ---------------------------------------------------------------------------

def _seed_completed_job() -> str:
    """Insert a completed job with a small timeline into the store."""
    job_id = "test-job"
    events = [
        HapticEvent(
            timestamp_ms=0, duration_ms=200,
            effect_type=EffectType.IMPACT, intensity=0.8,
            motion=MotionVector(pitch=0.5),
            reasoning="Test impact",
        ),
        HapticEvent(
            timestamp_ms=500, duration_ms=300,
            effect_type=EffectType.SWAY, intensity=0.4,
            environment=EnvironmentEffects(wind=0.6),
            reasoning="Test wind",
        ),
    ]
    timeline = HapticTimeline(
        events=events,
        metadata=TimelineMetadata(video_duration_ms=5000, total_events=len(events)),
    )
    job = JobState(
        job_id=job_id,
        stage=PipelineStage.COMPLETE,
        timeline=timeline,
        video_path="/tmp/fake.mp4",
    )
    job_store[job_id] = job
    return job_id


def test_get_timeline_before_complete(client):
    job_id = "incomplete"
    job_store[job_id] = JobState(job_id=job_id, stage=PipelineStage.UPLOADING)
    resp = client.get(f"/api/haptic/{job_id}/timeline")
    assert resp.status_code == 400


def test_get_timeline(client):
    job_id = _seed_completed_job()
    resp = client.get(f"/api/haptic/{job_id}/timeline")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["events"]) == 2
    assert data["metadata"]["video_duration_ms"] == 5000


def test_update_timeline_filters_noops(client):
    job_id = _seed_completed_job()
    # Send events including a no-op (sway with zero motion, zero env)
    updated_events = [
        {
            "timestamp_ms": 0, "duration_ms": 200,
            "effect_type": "impact", "intensity": 0.8,
            "motion": {"pitch": 0.5, "yaw": 0.0, "heave": 0.0},
            "environment": {"wind": 0.0, "water": 0.0, "fog": 0.0, "strobe": 0.0, "scent": "none"},
            "reasoning": "Valid event",
        },
        {
            "timestamp_ms": 1000, "duration_ms": 100,
            "effect_type": "sway", "intensity": 0.3,
            "motion": {"pitch": 0.0, "yaw": 0.0, "heave": 0.0},
            "environment": {"wind": 0.0, "water": 0.0, "fog": 0.0, "strobe": 0.0, "scent": "none"},
            "reasoning": "This is a no-op",
        },
    ]
    resp = client.put(f"/api/haptic/{job_id}/timeline", json={"events": updated_events})
    assert resp.status_code == 200
    data = resp.json()
    # The no-op sway event should have been filtered out
    assert data["metadata"]["total_events"] == 1
    assert len(data["events"]) == 1
    assert data["events"][0]["effect_type"] == "impact"


def test_export_timeline(client):
    job_id = _seed_completed_job()
    resp = client.get(f"/api/haptic/{job_id}/export")
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "application/json"
    assert "attachment" in resp.headers.get("content-disposition", "")
    data = json.loads(resp.content)
    assert "events" in data
    assert "metadata" in data
