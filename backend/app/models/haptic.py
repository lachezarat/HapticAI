from pydantic import BaseModel, Field
from typing import Literal, Optional
from enum import Enum


class SceneType(str, Enum):
    ACTION = "action"
    DIALOGUE = "dialogue"
    AMBIENT = "ambient"
    TRANSITION = "transition"


class EffectType(str, Enum):
    IMPACT = "impact"
    SWAY = "sway"
    VIBRATION = "vibration"
    FREEFALL = "freefall"
    ACCELERATION = "acceleration"


class ScentType(str, Enum):
    NONE = "none"
    FOREST = "forest"
    OCEAN = "ocean"
    SMOKE = "smoke"
    FLOWERS = "flowers"


class SceneSegment(BaseModel):
    start_ms: int = Field(..., description="Start time in milliseconds")
    end_ms: int = Field(..., description="End time in milliseconds")
    scene_type: SceneType = Field(..., description="Type of scene")
    intensity: float = Field(..., ge=0.0, le=1.0, description="Haptic intensity 0.0-1.0")
    description: str = Field(..., description="Brief description of the scene")


class MotionVector(BaseModel):
    pitch: float = Field(0.0, ge=-1.0, le=1.0, description="Forward/backward tilt")
    yaw: float = Field(0.0, ge=-1.0, le=1.0, description="Left/right tilt")
    heave: float = Field(0.0, ge=-1.0, le=1.0, description="Up/down motion")


class EnvironmentEffects(BaseModel):
    wind: float = Field(0.0, ge=0.0, le=1.0)
    water: float = Field(0.0, ge=0.0, le=1.0)
    fog: float = Field(0.0, ge=0.0, le=1.0)
    strobe: float = Field(0.0, ge=0.0, le=1.0)
    scent: ScentType = Field(ScentType.NONE)


class HapticEvent(BaseModel):
    timestamp_ms: int = Field(..., description="Event start time in milliseconds")
    duration_ms: int = Field(..., ge=50, le=5000, description="Event duration in milliseconds")
    effect_type: EffectType = Field(..., description="Type of physical effect")
    motion: MotionVector = Field(default_factory=MotionVector)
    environment: EnvironmentEffects = Field(default_factory=EnvironmentEffects)
    intensity: float = Field(..., ge=0.0, le=1.0, description="Overall intensity")
    reasoning: str = Field("", description="AI reasoning for this event")


class TimelineMetadata(BaseModel):
    video_duration_ms: int = 0
    total_events: int = 0
    scene_segments: list[SceneSegment] = []
    narrative_summary: str = ""
    processing_time_sec: float = 0.0
    pro_model: str = ""
    video_fps: int = 24
    total_segments: int = 0


class HapticTimeline(BaseModel):
    events: list[HapticEvent] = []
    metadata: TimelineMetadata = Field(default_factory=TimelineMetadata)


# ---------------------------------------------------------------------------
# Shared helpers — canonical implementations used across routers & services
# ---------------------------------------------------------------------------

_MOTION_EPS = 1e-3
_ENV_EPS = 1e-3
_INTENSITY_EPS = 1e-3


def clamp(value: float, min_val: float, max_val: float) -> float:
    """Clamp *value* to [min_val, max_val]."""
    return max(min_val, min(max_val, float(value)))


def motion_magnitude(event: HapticEvent) -> float:
    """Sum of absolute pitch + yaw + heave."""
    return abs(event.motion.pitch) + abs(event.motion.yaw) + abs(event.motion.heave)


def environment_max(event: HapticEvent) -> float:
    """Max of wind / water / fog / strobe."""
    return max(event.environment.wind, event.environment.water, event.environment.fog, event.environment.strobe)


def is_no_op(event: HapticEvent) -> bool:
    """Return True when an event carries no perceptible effect.

    Checks intensity first (catches zero-intensity events regardless of type),
    then allows IMPACT/VIBRATION to pass even with zero motion, and finally
    drops anything else that has zero motion + zero environment.
    """
    if (
        event.intensity <= _INTENSITY_EPS
        and motion_magnitude(event) <= _MOTION_EPS
        and environment_max(event) <= _ENV_EPS
        and event.environment.scent == ScentType.NONE
    ):
        return True

    if event.effect_type in (EffectType.IMPACT, EffectType.VIBRATION):
        return False

    if motion_magnitude(event) <= _MOTION_EPS and environment_max(event) <= _ENV_EPS and event.environment.scent == ScentType.NONE:
        return True

    return False
