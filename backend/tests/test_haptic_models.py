"""Tests for Pydantic haptic models and canonical helper functions."""

import pytest
from pydantic import ValidationError

from app.models.haptic import (
    EffectType, ScentType, SceneType,
    MotionVector, EnvironmentEffects, HapticEvent, SceneSegment,
    TimelineMetadata, HapticTimeline,
    clamp, motion_magnitude, environment_max, is_no_op,
)


# ---------------------------------------------------------------------------
# clamp()
# ---------------------------------------------------------------------------

class TestClamp:
    def test_within_range(self):
        assert clamp(0.5, 0.0, 1.0) == 0.5

    def test_below_min(self):
        assert clamp(-2.0, 0.0, 1.0) == 0.0

    def test_above_max(self):
        assert clamp(5.0, 0.0, 1.0) == 1.0

    def test_at_boundaries(self):
        assert clamp(0.0, 0.0, 1.0) == 0.0
        assert clamp(1.0, 0.0, 1.0) == 1.0

    def test_negative_range(self):
        assert clamp(0.0, -1.0, 1.0) == 0.0
        assert clamp(-1.5, -1.0, 1.0) == -1.0

    def test_coerces_to_float(self):
        result = clamp(3, 0, 10)
        assert isinstance(result, float)


# ---------------------------------------------------------------------------
# Pydantic model validation
# ---------------------------------------------------------------------------

class TestMotionVector:
    def test_defaults_to_zero(self):
        mv = MotionVector()
        assert mv.pitch == 0.0
        assert mv.yaw == 0.0
        assert mv.heave == 0.0

    def test_rejects_out_of_range(self):
        with pytest.raises(ValidationError):
            MotionVector(pitch=1.5)
        with pytest.raises(ValidationError):
            MotionVector(yaw=-1.5)

    def test_accepts_boundary_values(self):
        mv = MotionVector(pitch=-1.0, yaw=1.0, heave=0.0)
        assert mv.pitch == -1.0
        assert mv.yaw == 1.0


class TestEnvironmentEffects:
    def test_defaults_to_zero(self):
        env = EnvironmentEffects()
        assert env.wind == 0.0
        assert env.scent == ScentType.NONE

    def test_rejects_negative(self):
        with pytest.raises(ValidationError):
            EnvironmentEffects(wind=-0.1)

    def test_rejects_above_one(self):
        with pytest.raises(ValidationError):
            EnvironmentEffects(fog=1.1)


class TestHapticEvent:
    def test_minimum_valid_event(self):
        event = HapticEvent(timestamp_ms=0, duration_ms=50, effect_type=EffectType.IMPACT, intensity=0.5)
        assert event.timestamp_ms == 0
        assert event.duration_ms == 50

    def test_rejects_short_duration(self):
        with pytest.raises(ValidationError):
            HapticEvent(timestamp_ms=0, duration_ms=10, effect_type=EffectType.IMPACT, intensity=0.5)

    def test_rejects_long_duration(self):
        with pytest.raises(ValidationError):
            HapticEvent(timestamp_ms=0, duration_ms=6000, effect_type=EffectType.IMPACT, intensity=0.5)

    def test_rejects_invalid_intensity(self):
        with pytest.raises(ValidationError):
            HapticEvent(timestamp_ms=0, duration_ms=100, effect_type=EffectType.IMPACT, intensity=1.5)

    def test_default_motion_and_env(self):
        event = HapticEvent(timestamp_ms=0, duration_ms=100, effect_type=EffectType.SWAY, intensity=0.5)
        assert event.motion.pitch == 0.0
        assert event.environment.wind == 0.0
        assert event.reasoning == ""


class TestEnums:
    def test_effect_types(self):
        assert EffectType("impact") == EffectType.IMPACT
        assert EffectType("vibration") == EffectType.VIBRATION
        with pytest.raises(ValueError):
            EffectType("earthquake")

    def test_scent_types(self):
        assert ScentType("forest") == ScentType.FOREST
        with pytest.raises(ValueError):
            ScentType("lavender")

    def test_scene_types(self):
        assert SceneType("action") == SceneType.ACTION
        assert SceneType("dialogue") == SceneType.DIALOGUE


class TestHapticTimeline:
    def test_serialization_roundtrip(self):
        event = HapticEvent(
            timestamp_ms=1000, duration_ms=200,
            effect_type=EffectType.IMPACT, intensity=0.8,
            motion=MotionVector(pitch=0.5, yaw=-0.3, heave=0.1),
            environment=EnvironmentEffects(wind=0.4, scent=ScentType.OCEAN),
            reasoning="Test event",
        )
        timeline = HapticTimeline(
            events=[event],
            metadata=TimelineMetadata(video_duration_ms=5000, total_events=1),
        )
        data = timeline.model_dump()
        restored = HapticTimeline(**data)
        assert len(restored.events) == 1
        assert restored.events[0].timestamp_ms == 1000
        assert restored.events[0].motion.pitch == 0.5
        assert restored.events[0].environment.scent == ScentType.OCEAN
        assert restored.metadata.video_duration_ms == 5000


# ---------------------------------------------------------------------------
# motion_magnitude / environment_max / is_no_op
# ---------------------------------------------------------------------------

def _make_event(**kwargs) -> HapticEvent:
    """Helper: create a HapticEvent with sensible defaults, override with kwargs."""
    defaults = dict(timestamp_ms=0, duration_ms=100, effect_type=EffectType.SWAY, intensity=0.5)
    defaults.update(kwargs)
    return HapticEvent(**defaults)


class TestMotionMagnitude:
    def test_zero_motion(self):
        event = _make_event(motion=MotionVector())
        assert motion_magnitude(event) == 0.0

    def test_positive_values(self):
        event = _make_event(motion=MotionVector(pitch=0.5, yaw=0.3, heave=0.2))
        assert motion_magnitude(event) == pytest.approx(1.0)

    def test_negative_values_absolute(self):
        event = _make_event(motion=MotionVector(pitch=-1.0, yaw=-1.0, heave=-1.0))
        assert motion_magnitude(event) == pytest.approx(3.0)


class TestEnvironmentMax:
    def test_all_zero(self):
        event = _make_event()
        assert environment_max(event) == 0.0

    def test_returns_max(self):
        event = _make_event(environment=EnvironmentEffects(wind=0.2, water=0.8, fog=0.1))
        assert environment_max(event) == pytest.approx(0.8)


class TestIsNoOp:
    def test_zero_everything_is_noop(self):
        event = _make_event(intensity=0.0, motion=MotionVector(), environment=EnvironmentEffects())
        assert is_no_op(event) is True

    def test_impact_with_zero_motion_is_not_noop(self):
        event = _make_event(effect_type=EffectType.IMPACT, intensity=0.5, motion=MotionVector())
        assert is_no_op(event) is False

    def test_vibration_with_zero_motion_is_not_noop(self):
        event = _make_event(effect_type=EffectType.VIBRATION, intensity=0.5, motion=MotionVector())
        assert is_no_op(event) is False

    def test_sway_with_zero_motion_zero_env_is_noop(self):
        event = _make_event(effect_type=EffectType.SWAY, intensity=0.5, motion=MotionVector())
        assert is_no_op(event) is True

    def test_sway_with_motion_is_not_noop(self):
        event = _make_event(
            effect_type=EffectType.SWAY, intensity=0.5,
            motion=MotionVector(pitch=0.5),
        )
        assert is_no_op(event) is False

    def test_env_only_event_is_not_noop(self):
        event = _make_event(
            effect_type=EffectType.SWAY, intensity=0.5,
            environment=EnvironmentEffects(wind=0.5),
        )
        assert is_no_op(event) is False

    def test_scent_only_is_not_noop(self):
        event = _make_event(
            effect_type=EffectType.SWAY, intensity=0.5,
            environment=EnvironmentEffects(scent=ScentType.FOREST),
        )
        assert is_no_op(event) is False

    def test_zero_intensity_zero_everything_is_noop(self):
        event = _make_event(effect_type=EffectType.IMPACT, intensity=0.0, motion=MotionVector())
        assert is_no_op(event) is True
